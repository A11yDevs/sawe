"""F03, PR 03: one technical review, published once by an isolated publisher and proven by its receipt and by reading it again.

A1 to A10 are the cases of its specification. The transport that writes is simulated, as is the authorization:
nothing here reaches GitHub, and the composition by default has no publisher.
"""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from acp_fixtures import BASE, H1, H2, H3, PR, REPO, PullRequest, finding, proposal, responds_to
from sawe.authorization import parameters_digest
from sawe.contracts import digest
from sawe.engine import Action, Decision, Engine
from sawe.journal import Journal, JournalError, StaleError
from sawe.opa import OPA
from sawe_dev.published import version_of
from sawe_orca import publishing
from sawe_orca.publishing import PublisherError, ReviewPublisher
from sawe_orca.github import GitHub, GitHubError
from sawe_orca.orca import OrcaError, OrcaMismatch
from sawe_orca.runtime import OrcaRuntime
from test_acquisition import Hall, calm, hall_profile, shift
from test_documents import needs_opa
from test_managed import ISSUE, OPERATIONS, TARGET

LEAF = 'report_published@0'
CONTRACTED = {**OPERATIONS, 'contracts': ['technical_review']}


class Allows:
    """The policy when it is not what is tested: it wants every fact, as the one of ``POLICY``, which knows nothing of
    ``execution_publishable`` nor of ``authorized_scoped`` (V08-R1) and wants the execution running."""

    def evaluate(self, action, facts):
        lacking = sorted(k for k, v in facts.items() if not v and k not in (
            'already_called', 'execution_publishable', 'authorized_scoped'))
        return Decision(not lacking, tuple(lacking))


class Says:
    def __init__(self, allowed):
        self.allowed = allowed

    def evaluate(self, action, facts):
        return Decision(self.allowed, () if self.allowed else ('NO',))


OMITTED = object()  # a field the answer leaves out


class Press(Hall):
    """A hall with a publisher whose requests to GitHub are simulated: ``posted`` has each one that was made."""

    def __init__(self, path, capsys):
        super().__init__(path, capsys, operations=CONTRACTED)
        self.posted, self.answer, self.before_post, self.after_post = [], {}, lambda: None, lambda: None

    @property
    def journal(self):
        return Journal(self.path / 'state/journal.db')

    def post(self, path, payload):
        self.before_post()
        self.posted.append((path, payload))
        number = self.pull.post(payload['body'], 'review')[1]
        self.pull.reviews[-1]['commit'] = {'oid': payload['commit_id']}
        self.after_post()
        answer = {'id': number, 'node_id': f'PRR_{number}', 'commit_id': payload['commit_id'], 'state': 'COMMENTED', 'body': payload['body'],
                  'html_url': f'https://github.com/{REPO}/pull/{PR}#pullrequestreview-{number}',
                  'pull_request_url': f'https://api.github.com/repos/{REPO}/pulls/{PR}', 'submitted_at': '2026-01-01T00:00:00Z', **self.answer}
        return {k: v for k, v in answer.items() if v is not OMITTED}

    def starts(self, number=1, purpose='technical_review'):
        dispatch = self.host.dispatch(number, 'reviewer')
        self.register(dispatch, purpose)
        return dispatch

    def operation(self, dispatch):
        return self.journal.by_dispatch(dispatch, 'orca')

    def contract(self, dispatch):
        return json.loads(self.operation(dispatch)['expectation'])['contract']

    def authorization(self, dispatch, body, **change):
        operation = self.operation(dispatch)
        try:
            material = publishing.material(operation, json.loads(operation['expectation']), body)
        except (KeyError, TypeError):  # a contract that binds nothing: whatever it would be for
            material = {}
        return {'approved': True, 'authority_id': 'me', 'expires_at': '2999-01-01T00:00:00Z', 'profile': 'p', 'target': TARGET,
                'capabilities': [publishing.CAPABILITY], 'parameters_digest': parameters_digest(material), **change}

    def publishes(self, dispatch, body, *, decision=None, live=True, publisher=None, **change):
        """One request to publish, as a process of its own would make it."""
        runtime = OrcaRuntime(**self.transports(), validator=self.validate, runtimes={},
                              publisher=publisher or ReviewPublisher(self.post))
        capability = runtime.capability(publishing.ADAPTER, publishing.CAPABILITY, {}, profile=hall_profile(self), parameters={},
                                        authorization=self.authorization(dispatch, body, **change), journal=self.journal)
        return Engine(decision or Allows(), {publishing.CAPABILITY: capability}).run(
            Action(publishing.CAPABILITY, TARGET, {'operation': self.operation(dispatch)['operation_id'], 'body': body}), execute=live)

    def ends(self, dispatch, state='succeeded', liveness='exited'):
        self.host.finish(dispatch, state, liveness)
        return self.track(dispatch)


def written(kind='technical-review', *findings, head=H1, base=BASE, **changes):
    """A report that nobody published yet."""
    draft = PullRequest(head, base)
    draft.report(kind, findings, **changes)
    return (draft.reviews or draft.comments)[-1]['body']


def leaf(result):
    return result['observation']['evaluation']['requirements'][0]


def told(result):
    """(state, objective, whether the effect is satisfied, how surely it is of this operation)."""
    return (result['state'], result['observation']['objective']['status'], leaf(result)['satisfaction'],
            result['observation']['delivery']['status'])


COMMITTED = ('committed', 'proven', True, 'confirmed')


@pytest.fixture
def press(tmp_path, capsys):
    return Press(tmp_path, capsys)


# A1: the contract is of the operation ----------------------------------------------------

def test_A1_only_who_asks_for_a_contract_has_one_and_it_is_frozen(press):
    dispatch = press.starts()
    contract = press.contract(dispatch)
    assert contract['digest'] == digest(contract) and contract['rules']
    assert contract['binding'] == {
        **contract['binding'], 'target': TARGET, 'repository': REPO, 'pr': PR, 'profile': 'p', 'snapshot': {'head': H1, 'base': BASE},
        'operation': f'external:{dispatch}', 'execution': f'orca:{dispatch}'}
    # Registered again with another profile and another HEAD, it is the same one.
    path = press.path / 'profiles/p.json'
    profile = json.loads(path.read_text())
    profile['config']['operations'] = OPERATIONS
    path.write_text(json.dumps(profile))
    press.pull.head = H2
    press.register(dispatch, 'technical_review')
    assert press.contract(dispatch) == contract and leaf(press.track(dispatch))['id'] == LEAF
    other = press.starts(2)  # and without asking there is none
    assert 'contract' not in json.loads(press.operation(other)['expectation'])
    assert 'evaluation' not in press.track(other)['observation']


def test_A1_an_operation_of_before_the_contract_keeps_what_it_was_registered_with(tmp_path, capsys):
    hall = Hall(tmp_path, capsys)
    dispatch = hall.host.dispatch(1, 'reviewer')
    hall.register(dispatch, 'technical_review')
    path = tmp_path / 'profiles/p.json'
    profile = json.loads(path.read_text())
    profile['config']['operations'] = CONTRACTED
    path.write_text(json.dumps(profile))
    hall.pull.report('technical-review')
    hall.host.publish(dispatch, hall.pull)
    hall.host.finish(dispatch)
    result = hall.track(dispatch)
    assert 'evaluation' not in result['observation'] and result['observation']['objective']['effects']['report_published'] is True


def test_A1_the_other_purposes_keep_their_meaning(press):
    dispatch = press.host.dispatch(1, 'developer')
    press.register(dispatch)
    assert 'contract' not in json.loads(press.operation(dispatch)['expectation'])


@pytest.mark.parametrize('contracts', [['implementation'], 'technical_review', [1], ['technical_review', 'other']])
def test_A1_a_contract_nobody_defined_is_refused(tmp_path, capsys, contracts):
    hall = Hall(tmp_path, capsys, operations={**OPERATIONS, 'contracts': contracts})
    hall.register(hall.host.dispatch(1, 'reviewer'), 'technical_review', code=1)


@pytest.mark.parametrize('change', [{'effects': ['report_published', 'head_advanced']}, {'reports': ['architectural-review']}])
def test_A1_a_purpose_that_asks_for_something_else_has_no_such_contract(tmp_path, capsys, change):
    purposes = OPERATIONS['purposes']
    hall = Hall(tmp_path, capsys, operations={**CONTRACTED, 'purposes': {
        **purposes, 'technical_review': {**purposes['technical_review'], **change}}})
    hall.register(hall.host.dispatch(1, 'reviewer'), 'technical_review', code=1)


def test_A1_the_pr_has_to_be_the_target(press):
    """One that an issue leads to is not the one that was asked for."""
    issue, first = f'{REPO}#{ISSUE}', press.host.dispatch(1, 'developer')
    press.register(first, target=issue)
    press.run('operation', 'associate', first, '--profile', 'p', '--pr', str(PR))
    second = press.host.dispatch(2, 'reviewer')
    press.register(second, 'technical_review', target=issue, code=1)
    assert press.operation(second) is None


def test_A1_a_contract_needs_revisions_that_are_known(press):
    press.pull.head = H1[:8]
    dispatch = press.host.dispatch(1, 'reviewer')
    press.register(dispatch, 'technical_review', code=1)
    assert press.operation(dispatch) is None


@pytest.mark.parametrize('break_it, why', [
    (lambda c: c.update(schema=99), 'contract_form_not_supported'),
    (lambda c: c['binding'].update(pr=1), 'contract_altered'),
    (lambda c: (c['requires']['all_of'][0].update(version=2), c.update(digest=digest(c))), 'effect_not_supported'),
])
def test_A1_a_contract_that_cannot_be_judged_is_judged_by_nothing_else(press, break_it, why):
    dispatch = press.starts()
    operation = press.operation(dispatch)
    expectation = json.loads(operation['expectation'])
    break_it(expectation['contract'])
    with press.journal.transaction() as connection:
        connection.execute('update operations set expectation=? where operation_id=?', (json.dumps(expectation), operation['operation_id']))
    # The session saw a publication, which is what proves it where there is no contract.
    press.pull.report('technical-review')
    press.host.publish(dispatch, press.pull)
    try:
        assert press.publishes(dispatch, written(), decision=Says(True))['status'] == 'denied'
    except JournalError as exc:
        assert 'contract_supported' in str(exc)
    result = press.ends(dispatch)
    assert result['state'] == 'worker_completed' and result['observation']['objective']['status'] == 'unproven'
    assert result['observation']['evaluation']['unsupported'] == why and not press.posted


# A2: its receipt, and the publication as it is read ---------------------------------------

@pytest.mark.parametrize('simulated', [False, True], ids=['gh', 'simulated'])
def test_A2_a_receipt_and_the_publication_it_names_prove_the_effect(press, simulated):
    press.simulated = simulated
    dispatch, body = press.starts(), written()
    result = press.publishes(dispatch, body)
    assert result['receipt']['outcome'] == 'answered'
    path, payload = press.posted[0]
    assert path == f'repos/{REPO}/pulls/{PR}/reviews' and payload == {'commit_id': H1, 'event': 'COMMENT', 'body': body}
    running = press.track(dispatch)
    assert told(running) == ('submitted', 'proven', True, 'confirmed')  # proven, and not over
    assert told(press.ends(dispatch)) == COMMITTED
    assert press.track(dispatch)['state'] == 'committed'


@pytest.mark.parametrize('liveness, state', [('live', 'submitted'), ('unverifiable', 'submitted'), ('exited', 'committed')])
def test_A2_only_an_operation_that_ended_is_settled(press, liveness, state):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    assert press.ends(dispatch, liveness=liveness)['state'] == state


def test_A2_what_is_proven_and_not_accepted_is_not_committed(press):
    dispatch = press.host.dispatch(1, 'developer')  # another profile than the one of the role
    press.register(dispatch, 'technical_review')
    press.publishes(dispatch, written())
    assert told(press.ends(dispatch)) == ('worker_completed', *COMMITTED[1:])


def test_A2_the_journal_keeps_no_text(press):
    dispatch, body = press.starts(), written()
    press.publishes(dispatch, body)
    press.ends(dispatch)
    kept = json.dumps([press.journal.events(press.operation(dispatch)['operation_id']), press.operation(dispatch)])
    assert version_of(body) in kept and 'Synthetic example' not in kept and 'acessilia-agent-report' not in kept


# A3: whose it is -------------------------------------------------------------------------

def test_A3_without_a_receipt_nothing_else_attributes_it(press):
    """The session of the agent shows the publication, and so does its date: that proves nothing here."""
    dispatch = press.starts()
    press.pull.report('technical-review')
    press.host.publish(dispatch, press.pull)
    result = press.ends(dispatch)
    assert told(result) == ('worker_completed', 'unproven', None, 'consistent')
    assert leaf(result)['reasons'] == ['attribution_consistent']
    assert press.next()['next'] != 'technical_review'  # the work went on, whoever did it


def test_A3_the_transcript_and_the_clock_change_nothing(press):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    press.track(dispatch)
    first = press.track(dispatch)['observation']
    press.host.say(dispatch, command=f'gh api repos/{REPO}/pulls/{PR}/reviews -F body=@r.md', answer=json.dumps({'id': 7}))
    press.host.say(dispatch, 'I published review 7 and it was not me.')
    again = press.track(dispatch)['observation']
    assert (again['evaluation'], again['objective'], again['delivery']) == (first['evaluation'], first['objective'], first['delivery'])


@pytest.mark.parametrize('change, why', [
    (lambda call: call['answer'].update(commit=H3), 'another_commit'),
    (lambda call: call['answer'].update(publisher='another'), 'another_publisher'),
    (lambda call: call['answer']['publication'].update(repository='o/r'), 'receipt_of_another_target'),
    (lambda call: call['answer']['publication'].update(pr=1), 'receipt_of_another_target'),
    (lambda call: call['answer']['publication'].update(node='PRR_9'), 'receipt_of_another_node'),
    (lambda call: call['answer'].update(conflict=['text']), 'receipt_in_conflict'),
    (lambda call: call['intent'].update(version='0' * 64), 'another_text'),
    (lambda call: call['intent'].update(base=H3), 'another_snapshot'),
    (lambda call: call['intent'].update(report='other'), 'another_report'),
    (lambda call: call['answer']['publication'].update(number=1), None),
    (lambda call: call['answer']['publication'].update(kind='issue_comment'), None),
    (lambda call: call.update(execution='orca:ctx_other'), None),
    (lambda call: call.update(effect='other'), None),
])
def test_A3_a_receipt_of_something_else_confirms_nothing(press, monkeypatch, change, why):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    real = Journal.calls

    def altered(self, operation):
        calls = real(self, operation)
        for call in calls:
            change(call)
        return calls
    monkeypatch.setattr(Journal, 'calls', altered)
    result = press.ends(dispatch)
    assert told(result) == ('worker_completed', 'unproven', None, 'associated' if why else 'consistent')
    assert why is None or why in leaf(result)['reasons']


def test_A3_the_receipt_of_one_operation_is_not_of_another(press):
    one, other = press.starts(1), press.starts(2)
    press.publishes(one, written())
    assert told(press.ends(one)) == COMMITTED
    assert told(press.ends(other)) == ('worker_completed', 'unproven', None, 'consistent')


# A4: what stops proving it ------------------------------------------------------------------

@pytest.mark.parametrize('change, why', [
    ({'includesCreatedEdit': True}, 'edited'), ({'includesCreatedEdit': None}, 'edition_not_known'),
    ({'commit': {'oid': H3}}, 'review_of_another_commit'), ({'commit': None}, 'review_commit_unknown'),
    ({'state': 'DISMISSED'}, None), ({'submittedAt': None}, 'review_submission_unknown')])
def test_A4_the_publication_has_to_stand(press, change, why):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    press.pull.reviews[-1].update(change)
    result = press.ends(dispatch)
    if why is None:  # dismissing it later does not say that it was not published
        assert told(result) == COMMITTED
        return
    assert told(result) == ('worker_completed', 'unproven', None, 'associated') and why in leaf(result)['reasons']


def test_A4_a_review_nobody_submitted_is_not_the_one_of_the_receipt(press):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    press.pull.reviews[-1]['state'] = 'PENDING'
    result = press.ends(dispatch, 'failed')
    assert told(result) == ('worker_completed', 'unproven', None, 'none') and leaf(result)['reasons'] == ['receipt_not_submitted']


def test_A4_two_reviews_with_the_number_of_the_receipt_prove_neither(press):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    mine = press.pull.reviews[-1]
    press.pull.reviews.append({**mine, 'id': f'{mine["id"]}x', 'fullDatabaseId': mine['id'].partition('_')[2]})
    result = press.ends(dispatch)
    assert told(result)[:3] == ('worker_completed', 'unproven', None)
    assert {'publication_ambiguous', 'attribution_associated'} <= set(leaf(result)['reasons'])


@pytest.mark.parametrize('verdict', [None, False])
def test_A4_a_report_nobody_validated_proves_nothing(press, verdict):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    press.validate = lambda report: verdict
    assert told(press.ends(dispatch, 'failed'))[:3] == ('worker_completed', 'unproven', None)


@pytest.mark.parametrize('accepted', [None, False])
def test_A4_a_report_nobody_validated_is_not_published(press, accepted):
    dispatch = press.starts()
    press.validate = lambda report: accepted
    assert press.publishes(dispatch, written())['reasons'] == ['report_admissible'] and not press.posted


def test_A4_a_report_that_was_not_accepted_may_be_its_own(press):
    dispatch = press.starts()
    press.pull.report('technical-review')
    press.validate = lambda report: False
    result = press.ends(dispatch, 'failed')
    assert told(result) == ('worker_completed', 'unproven', None, 'none') and leaf(result)['reasons'] == ['report_not_accepted']


def test_A4_what_was_proven_is_kept_and_doubted_until_it_is_seen_again_as_it_was(press):
    dispatch, body = press.starts(), written()
    press.publishes(dispatch, body)
    review = press.pull.reviews[-1]
    assert leaf(press.track(dispatch))['satisfaction'] is True
    review.update(body=written(limitations=['Another.']), includesCreatedEdit=True)
    doubted = leaf(press.track(dispatch))
    assert doubted['satisfaction'] is None and {'another_text', 'edited'} <= {a['why'] for a in doubted['against']}
    proven, = [w for w in doubted['witnesses'] if w.get('proven')]
    assert proven['satisfaction'] is None and len(doubted['witnesses']) == 2  # what it showed, and what it shows now
    press.pull.reviews.remove(review)
    assert 'not_found' in {a['why'] for a in leaf(press.track(dispatch))['against']}
    review.update(body=body, includesCreatedEdit=False)
    press.pull.reviews.append(review)
    assert told(press.ends(dispatch)) == COMMITTED


def test_A4_an_independent_publication_does_not_lend_its_competence(press):
    """Another report of the same type stands; the one of the receipt does not. Neither completes the other."""
    dispatch = press.starts()
    press.publishes(dispatch, written())
    press.pull.reviews[-1]['includesCreatedEdit'] = True
    press.pull.report('technical-review')
    result = press.ends(dispatch)
    assert told(result)[:3] == ('worker_completed', 'unproven', None) and len(leaf(result)['witnesses']) == 2


def test_A4_one_that_is_competent_is_not_spoiled_by_another(press):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    press.pull.report('technical-review')
    press.pull.reviews[-1]['includesCreatedEdit'] = True
    assert told(press.ends(dispatch)) == COMMITTED


# A5: the revisions --------------------------------------------------------------------------

@pytest.mark.parametrize('move', [{'head': H2}, {'base': H3}, {'state': 'CLOSED'}])
def test_A5_what_changed_before_it_is_not_published(press, move):
    dispatch, body = press.starts(), written()
    for name, value in move.items():
        setattr(press.pull, name, value)
    assert press.publishes(dispatch, body) == {'status': 'denied', 'reasons': ['snapshot_current']}
    with pytest.raises(JournalError, match='snapshot_current'):  # nor does a policy that allows it decide it alone
        press.publishes(dispatch, body, decision=Says(True))
    assert not press.posted and not press.journal.calls(press.operation(dispatch)['operation_id'])


def test_A5_it_is_read_again_after_the_policy_decided(press):
    dispatch, body = press.starts(), written()

    class Slow(Allows):
        def evaluate(self, action, facts):
            decided = super().evaluate(action, facts)
            press.pull.head = H2
            return decided
    with pytest.raises(JournalError, match='snapshot_current'):
        press.publishes(dispatch, body, decision=Slow())
    assert not press.posted


@pytest.mark.parametrize('move', [{'head': H2}, {'base': H3}])
def test_A5_what_changes_after_it_makes_it_history(press, move):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    for name, value in move.items():
        setattr(press.pull, name, value)
    result = press.ends(dispatch)
    assert told(result) == COMMITTED and leaf(result)['applicability'] == 'historical'
    snapshots = result['observation']['snapshots']
    assert snapshots['applies_to_current'] is False and snapshots['delivered']['head'] == H1
    assert 'head' not in move or press.next()['next'] == 'implementation'  # it says nothing of the new HEAD


def test_A5_the_base_it_froze_the_one_it_says_and_the_one_of_now_are_three(press):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    press.pull.reviews[-1]['body'] = written(base=H2)  # as if it had been published saying so
    press.pull.base = H3
    result = press.ends(dispatch)
    evidence = result['observation']['evaluation']['evidence'][leaf(result)['witnesses'][0]['ref']]
    assert (press.contract(dispatch)['binding']['snapshot']['base'], evidence['snapshot']['base'],
            result['observation']['snapshots']['current']['base']) == (BASE, H2, H3)
    assert leaf(result)['satisfaction'] is not True and 'another_reference:base' in leaf(result)['reasons']


@pytest.mark.parametrize('body', [
    lambda: written(head=H2), lambda: written(base=H3), lambda: written('architectural-review'), lambda: written(pr=1),
    lambda: written(repository='o/r'), lambda: 'No report.', lambda: written() + written(), lambda: written(role='architect'),
    lambda: written() + '<!-- acessilia-agent-report: json\n{}\n-->'])
def test_A5_what_is_not_the_report_of_the_contract_is_not_published(press, body):
    dispatch = press.starts()
    assert press.publishes(dispatch, body()) == {'status': 'denied', 'reasons': ['report_admissible']}
    assert not press.posted


# Who may publish, and what it is for ----------------------------------------------------------

@pytest.mark.parametrize('change', [{'approved': False}, {'expires_at': '2000-01-01T00:00:00Z'}, {'capabilities': ['dispatch_developer']},
                                    {'authority_id': None}, {'target': f'{REPO}#1'}, {'profile': 'q'}, {'parameters_digest': None}])
def test_an_authorization_is_for_this_text_and_this_execution(press, change):
    dispatch, body = press.starts(), written()
    assert press.publishes(dispatch, body, **change) == {'status': 'denied', 'reasons': ['authorized']}
    with pytest.raises(JournalError, match='authorized'):
        press.publishes(dispatch, body, decision=Says(True), **change)
    of_another = press.authorization(dispatch, written())['parameters_digest']
    assert press.publishes(dispatch, body, parameters_digest=of_another)['status'] == 'denied'
    assert not press.posted


def test_a_policy_that_denies_is_obeyed_and_looking_publishes_nothing(press):
    dispatch, body = press.starts(), written()
    assert press.publishes(dispatch, body, decision=Says(False)) == {'status': 'denied', 'reasons': ['NO']}
    assert press.publishes(dispatch, body, live=False) == {'status': 'observed', 'allowed': True}
    assert not press.posted and not press.journal.calls(press.operation(dispatch)['operation_id'])


@pytest.mark.parametrize('liveness', ['exited', 'unverifiable'])
def test_only_an_execution_known_to_be_running_publishes(press, liveness):
    dispatch, body = press.starts(), written()
    press.host.finish(dispatch, 'ready', liveness)
    assert press.publishes(dispatch, body)['reasons'] == ['execution_running']
    assert not press.posted


class Records:
    """A policy that allows, and keeps the facts it was asked on."""

    def __init__(self):
        self.facts = None

    def evaluate(self, action, facts):
        self.facts = dict(facts)
        return Decision(True, ())


def asked_on(press, dispatch, body):
    records = Records()
    assert press.publishes(dispatch, body, decision=records, live=False)['status'] == 'observed'
    return records.facts


# P072-R1: a worker that ended well may have its report published -------------------------------

def test_V1_a_worker_that_exited_and_succeeded_is_publishable_though_not_running(press):
    dispatch, body = press.starts(), written()
    press.host.finish(dispatch, 'succeeded', 'exited')  # its resource released while a human authorized
    facts = asked_on(press, dispatch, body)
    assert facts['execution_running'] is False and facts['execution_publishable'] is True
    assert press.publishes(dispatch, body, decision=Says(True))['status'] == 'submitted' and len(press.posted) == 1
    assert told(press.ends(dispatch)) == COMMITTED and len(press.posted) == 1


@pytest.mark.parametrize('liveness', ['live', 'running'])
def test_V2_a_worker_that_runs_is_running_and_publishable(press, liveness):
    dispatch, body = press.starts(), written()
    press.host.finish(dispatch, 'working', liveness)
    facts = asked_on(press, dispatch, body)
    assert facts['execution_running'] is True and facts['execution_publishable'] is True


@pytest.mark.parametrize('state, liveness', [
    *((state, 'exited') for state in ('ready', 'failed', 'cancelled', 'stopped', 'unknown', '', None, 7)),
    ('succeeded', 'unverifiable'), ('succeeded', None), ('succeeded', 'gone')])
def test_V3_any_other_end_is_not_publishable_and_nothing_is_posted(press, state, liveness):
    dispatch, body = press.starts(), written()
    press.host.finish(dispatch, state, liveness)
    facts = asked_on(press, dispatch, body)
    assert facts['execution_running'] is False and facts['execution_publishable'] is False
    with pytest.raises(JournalError, match='execution_publishable'):
        press.publishes(dispatch, body, decision=Says(True))
    assert not press.posted and not press.journal.calls(press.operation(dispatch)['operation_id'])


@pytest.mark.parametrize('broken', [OrcaError('down'), OrcaMismatch('another dispatch')])
def test_V3_an_orca_that_does_not_tell_is_not_publishable(press, broken):
    dispatch, body = press.starts(), written()
    press.host.finish(dispatch, 'succeeded', 'exited')
    press.broken['orca'] = broken
    facts = asked_on(press, dispatch, body)
    assert facts['execution_running'] is False and facts['execution_publishable'] is False
    with pytest.raises(JournalError, match='execution_publishable'):
        press.publishes(dispatch, body, decision=Says(True))
    assert not press.posted


@needs_opa
def test_V4_a_policy_that_wants_it_running_still_refuses_one_that_ended_well(press):
    policy = press.path / 'publish.rego'
    policy.write_text(POLICY)
    dispatch, body = press.starts(), written()
    press.host.finish(dispatch, 'succeeded', 'exited')
    assert press.publishes(dispatch, body, decision=OPA(policy, 'data.t.decision')) == {
        'status': 'denied', 'reasons': ['EXECUTION_RUNNING']}
    assert press.publishes(dispatch, body) == {'status': 'denied', 'reasons': ['execution_running']}
    assert not press.posted


def test_V5_one_that_ended_well_is_still_of_its_execution_and_its_open_operation(press):
    dispatch, body = press.starts(), written()
    press.host.finish(dispatch, 'succeeded', 'exited')
    press.host.workers[dispatch]['dispatch']['runId'] = 'run_2'
    facts = asked_on(press, dispatch, body)
    assert facts['execution_publishable'] is True and facts['execution_verified'] is False
    with pytest.raises(JournalError, match='execution_verified'):
        press.publishes(dispatch, body, decision=Says(True))
    assert not press.posted


# #117: what was tracked before it was published ---------------------------------------------------

@pytest.mark.parametrize('state, liveness, open_', [
    ('succeeded', 'exited', True), ('failed', 'exited', False), ('cancelled', 'exited', False), ('ready', 'live', False),
    ('succeeded', 'live', False), ('succeeded', 'unverifiable', False), (None, None, False)])
def test_a_tracked_operation_is_open_only_while_its_worker_is_known_to_have_ended_well(press, state, liveness, open_):
    """A-01, the rows of ``worker_completed``."""
    dispatch, body = press.starts(), written()
    assert press.ends(dispatch)['state'] == 'worker_completed'
    if state is None:
        press.broken['orca'] = OrcaError('down')
    else:
        press.host.finish(dispatch, state, liveness)
    assert asked_on(press, dispatch, body)['operation_open'] is open_
    if not open_:
        with pytest.raises(JournalError, match='operation_open'):
            press.publishes(dispatch, body, decision=Says(True))
        assert not press.posted and not press.journal.calls(press.operation(dispatch)['operation_id'])


@pytest.mark.parametrize('state', ['ready', 'succeeded', 'failed'])
def test_a_submitted_operation_is_open_whatever_its_worker_is(press, state):
    dispatch, body = press.starts(), written()
    press.host.finish(dispatch, state, 'exited')
    assert asked_on(press, dispatch, body)['operation_open'] is True


@pytest.mark.parametrize('state', ['uncertain', 'committed', 'failed', 'abandoned', 'not_committed', 'intended'])
def test_no_other_state_is_open_or_takes_a_call(press, state):
    """A-01 and A-02: the worker ended well, and that alone opens nothing."""
    dispatch, body = press.starts(), written()
    operation = press.operation(dispatch)['operation_id']
    press.host.finish(dispatch, 'succeeded', 'exited')
    with press.journal.transaction() as connection:
        connection.execute('update operations set state=? where operation_id=?', (state, operation))
    assert asked_on(press, dispatch, body)['operation_open'] is False
    with pytest.raises(JournalError, match='operation_open'):
        press.publishes(dispatch, body, decision=Says(True))
    with pytest.raises(JournalError, match='not the execution'):
        press.journal.begin_call(operation, execution=f'orca:{dispatch}', effect='e', intent={})
    assert not press.posted and not press.journal.calls(operation)


def test_the_worker_that_ended_well_has_to_be_its_own(press):
    dispatch, body = press.starts(), written()
    press.ends(dispatch)
    press.host.workers[dispatch]['dispatch']['runId'] = 'run_2'
    facts = asked_on(press, dispatch, body)
    assert facts['operation_open'] is False and facts['execution_verified'] is False


def test_a_review_tracked_before_it_was_published_is_still_published_once_and_committed(press):
    """A-02, A-04 and A-06."""
    dispatch, body = press.starts(), written()
    assert press.ends(dispatch)['state'] == 'worker_completed'
    for _ in range(2):  # the second only reads what the first recorded
        assert press.publishes(dispatch, body, decision=Says(True))['status'] == 'submitted' and len(press.posted) == 1
    assert press.operation(dispatch)['state'] == 'worker_completed'  # publishing moves no state: track does
    assert told(press.track(dispatch)) == COMMITTED and len(press.posted) == 1
    with press.journal.transaction() as connection:
        assert connection.execute('pragma user_version').fetchone()[0] == 1


@pytest.mark.parametrize('change, lacking', [
    (lambda press: setattr(press.pull, 'head', H2), 'snapshot_current'), (lambda press: setattr(press.pull, 'base', H3), 'snapshot_current'),
    (lambda press: setattr(press, 'validate', lambda report: False), 'report_admissible')])
def test_everything_else_is_still_asked_of_one_that_was_tracked(press, change, lacking):
    """A-03"""
    dispatch, body = press.starts(), written()
    press.ends(dispatch)
    with pytest.raises(JournalError, match='authorized'):
        press.publishes(dispatch, body, decision=Says(True), approved=False)
    change(press)
    with pytest.raises(JournalError, match=lacking):
        press.publishes(dispatch, body, decision=Says(True))
    assert not press.posted and not press.journal.calls(press.operation(dispatch)['operation_id'])


def test_an_operation_that_is_over_publishes_nothing_whatever_its_worker_says_now(press):
    dispatch, body = press.starts(), written()
    press.ends(dispatch)
    press.host.finish(dispatch, 'ready', 'live')
    assert press.publishes(dispatch, body)['reasons'] == ['operation_open'] and not press.posted


def test_the_worker_has_to_be_the_one_that_was_registered(press):
    dispatch, body = press.starts(), written()
    press.host.workers[dispatch]['dispatch']['runId'] = 'run_2'
    assert press.publishes(dispatch, body)['reasons'] == ['execution_verified'] and not press.posted


@pytest.mark.parametrize('target, change', [(f'{REPO}#1', {}), (TARGET, {'body': ''}), (TARGET, {'operation': 'op_x'})])
def test_what_is_asked_has_to_be_of_the_operation(press, target, change):
    dispatch, body = press.starts(), written()
    runtime = OrcaRuntime(**press.transports(), validator=press.validate, runtimes={}, publisher=ReviewPublisher(press.post))
    capability = runtime.capability(publishing.ADAPTER, publishing.CAPABILITY, {}, profile=hall_profile(press), parameters={},
                                    authorization=press.authorization(dispatch, body), journal=press.journal)
    with pytest.raises(ValueError):
        capability.observe(Action(publishing.CAPABILITY, target, {
            'operation': press.operation(dispatch)['operation_id'], 'body': body, **change}))


def test_nothing_publishes_by_default(press):
    dispatch = press.starts()
    runtime = OrcaRuntime(**press.transports(), validator=press.validate, runtimes={})
    with pytest.raises(ValueError, match='unsupported capability'):
        runtime.capability(publishing.ADAPTER, publishing.CAPABILITY, {}, profile=hall_profile(press), parameters={},
                           authorization=press.authorization(dispatch, 'x'), journal=press.journal)


POLICY = '''package t
import rego.v1
needed := {"authorized", "operation_open", "contract_supported", "execution_verified", "execution_running", "snapshot_current", "report_admissible"}
reasons contains "UNSUPPORTED_ACTION" if { input.action.name != "publish_review" }
reasons contains upper(name) if { some name in needed; not input.facts[name] == true }
default allow := false
allow if { count(reasons) == 0 }
decision := {"allow": allow, "reasons": sort([r | some r in reasons])}
'''


@needs_opa
def test_the_policy_of_the_domain_decides_before_anything_is_written(press):
    policy = press.path / 'publish.rego'
    policy.write_text(POLICY)
    dispatch, body = press.starts(), written()
    opa = OPA(policy, 'data.t.decision')
    assert press.publishes(dispatch, body, decision=opa, approved=False) == {'status': 'denied', 'reasons': ['AUTHORIZED']}
    assert not press.posted
    assert press.publishes(dispatch, body, decision=opa)['status'] == 'submitted' and len(press.posted) == 1


# A6: an answer that does not come ----------------------------------------------------------------

class Crash(BaseException):
    """The process ends: nothing after this runs."""


def test_A6_a_timeout_after_it_may_have_been_written_is_not_called_again(press):
    dispatch, body = press.starts(), written()

    def late():
        raise TimeoutError
    press.after_post = late
    receipt = press.publishes(dispatch, body)['receipt']
    assert receipt['outcome'] == 'unresolved' and receipt['doubts'] == ['TimeoutError']
    press.after_post = lambda: None
    assert press.publishes(dispatch, body)['receipt']['outcome'] == 'unresolved' and len(press.posted) == 1
    result = press.ends(dispatch)
    # It is there, and nobody can tell that it is the one of this call.
    assert told(result) == ('worker_completed', 'unproven', None, 'consistent')


@pytest.mark.parametrize('answer', [{'id': None}, {'id': 'x'}, {'id': True}, {'id': 0}])
def test_A6_an_answer_without_an_identity_is_no_receipt(press, answer):
    dispatch, body = press.starts(), written()
    press.answer = answer
    assert press.publishes(dispatch, body)['receipt']['doubts'] == ['PublisherError']
    assert told(press.ends(dispatch))[:3] == ('worker_completed', 'unproven', None)


@pytest.mark.parametrize('answer, conflict', [
    ({'commit_id': H3}, 'commit'), ({'state': 'APPROVED'}, 'state'), ({'body': 'other'}, 'text'),
    ({'html_url': f'https://github.com/{REPO}/pull/1#pullrequestreview-9'}, 'target')])
def test_A6_an_answer_that_contradicts_the_call_is_kept_as_a_conflict(press, answer, conflict):
    dispatch = press.starts()
    press.answer = answer
    press.publishes(dispatch, written())
    call, = press.journal.calls(press.operation(dispatch)['operation_id'])
    assert conflict in call['answer']['conflict']
    result = press.ends(dispatch)
    assert told(result) == ('worker_completed', 'unproven', None, 'associated') and 'receipt_in_conflict' in leaf(result)['reasons']


@pytest.mark.parametrize('moment, posted', [('before_post', 0), ('after_post', 1)])
def test_A6_a_process_that_ended_after_reserving_is_not_replaced(press, moment, posted):
    dispatch, body = press.starts(), written()

    def crash():
        raise Crash
    setattr(press, moment, crash)
    with pytest.raises(Crash):
        press.publishes(dispatch, body)
    setattr(press, moment, lambda: None)
    assert press.publishes(dispatch, body)['receipt'] == {
        'call_id': press.journal.calls(press.operation(dispatch)['operation_id'])[0]['call_id'], 'outcome': 'unresolved', 'publication': None}
    assert len(press.posted) == posted
    result = press.ends(dispatch, 'failed')
    # Not even a worker that says it failed makes it a failure: the call may have had its effect.
    assert told(result)[:3] == ('worker_completed', 'unproven', None) and leaf(result)['absent'] is False


def test_A6_a_receipt_that_was_kept_is_recovered_by_another_process(press, monkeypatch):
    dispatch, body = press.starts(), written()
    real = Journal.record_call

    def then_crash(self, *args, **known):
        real(self, *args, **known)
        raise Crash
    monkeypatch.setattr(Journal, 'record_call', then_crash)
    with pytest.raises(Crash):
        press.publishes(dispatch, body)
    monkeypatch.undo()
    again = press.publishes(dispatch, body)['receipt']
    assert again['outcome'] == 'answered' and len(press.posted) == 1
    assert told(press.ends(dispatch)) == COMMITTED


def test_A6_an_answer_after_the_end_is_kept_and_changes_no_state(press):
    dispatch, body = press.starts(), written()
    press.after_post = lambda: (_ for _ in ()).throw(TimeoutError())
    press.publishes(dispatch, body)
    assert press.ends(dispatch)['state'] == 'worker_completed'
    operation = press.operation(dispatch)
    call, = press.journal.calls(operation['operation_id'])
    number = int(press.pull.reviews[-1]['id'].partition('_')[2])
    answer = {'publisher': ReviewPublisher.name, 'commit': H1, 'state': 'COMMENTED', 'publication': {
        'repository': REPO, 'pr': PR, 'kind': 'review', 'number': number, 'node': None}}
    press.journal.record_call(operation['operation_id'], call['call_id'], answer=answer)
    assert press.operation(dispatch)['state'] == 'worker_completed'
    assert told(press.track(dispatch)) == COMMITTED  # and the next look weighs it as any other
    press.journal.record_call(operation['operation_id'], call['call_id'], answer=answer)
    with pytest.raises(JournalError, match='not the same'):
        press.journal.record_call(operation['operation_id'], call['call_id'], answer={**answer, 'commit': H2})
    assert len([e for e in press.journal.events(operation['operation_id']) if e['kind'] == 'call_answered']) == 1


# A7: two at once --------------------------------------------------------------------------------

@pytest.mark.parametrize('same', [True, False])
def test_A7_of_two_at_once_one_calls(press, same):
    dispatch = press.starts()
    bodies = [body := written(), body if same else written()]
    entered, release = threading.Event(), threading.Event()

    def held():
        entered.set()
        assert release.wait(20)
    press.before_post = held
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(press.publishes, dispatch, bodies[0])
        assert entered.wait(20)
        try:
            if same:
                assert press.publishes(dispatch, bodies[1])['receipt']['outcome'] == 'unresolved'
            else:
                with pytest.raises(JournalError, match='another version'):
                    press.publishes(dispatch, bodies[1])
        finally:
            release.set()
        assert first.result()['receipt']['outcome'] == 'answered'
    assert len(press.posted) == 1 and told(press.ends(dispatch)) == COMMITTED


def test_A7_the_reservation_is_taken_once_by_many_connections(press):
    operation = press.operation(press.starts())
    start = threading.Barrier(4)

    def take(n):
        journal = press.journal
        start.wait(20)
        return journal.begin_call(operation['operation_id'], execution=f'orca:{operation["dispatch_id"]}', effect='e', intent={'n': n})
    with ThreadPoolExecutor(4) as pool:
        taken = list(pool.map(take, range(4)))
    assert [mine for _, mine in taken].count(True) == 1 and len({call['call_id'] for call, _ in taken}) == 1


def test_a_call_is_of_the_execution_in_progress(press):
    dispatch = press.starts()
    operation, journal = press.operation(dispatch)['operation_id'], press.journal
    with pytest.raises(JournalError, match='not the execution'):
        journal.begin_call(operation, execution='orca:ctx_other', effect='e', intent={})
    with pytest.raises(JournalError, match='unknown operation'):
        journal.begin_call('op_x', execution='e', effect='e', intent={})
    with pytest.raises(JournalError, match='unknown call'):
        journal.record_call(operation, 'call_x', doubt='x')
    call, _ = journal.begin_call(operation, execution=f'orca:{dispatch}', effect='e', intent={})
    for wrong in ({}, {'answer': {}, 'doubt': 'x'}):
        with pytest.raises(JournalError, match='either'):
            journal.record_call(operation, call['call_id'], **wrong)
    press.ends(dispatch)
    with pytest.raises(JournalError, match='not the execution'):
        journal.begin_call(operation, execution='orca:ctx_other', effect='another', intent={})
    assert journal.begin_call(operation, execution=f'orca:{dispatch}', effect='e', intent={})[1] is False
    assert journal.begin_call(operation, execution=f'orca:{dispatch}', effect='another', intent={})[1] is True  # it ended (#117)
    journal.abandon(operation, 'no', authority={'id': 'me'})
    with pytest.raises(JournalError, match='not the execution'):
        journal.begin_call(operation, execution=f'orca:{dispatch}', effect='a third', intent={})


# A8: what was not read ----------------------------------------------------------------------------

@pytest.mark.parametrize('simulated', [False, True], ids=['gh', 'simulated'])
def test_A8_what_was_not_read_is_neither_there_nor_absent(press, simulated):
    press.simulated = simulated
    dispatch = press.starts()
    if simulated:
        press.pull.report('technical-review')
        press.lost = {('review', press.pull._number)}
    else:
        press.lose('reviews')
    result = press.ends(dispatch, 'failed')
    assert told(result)[:3] == ('worker_completed', 'unproven', None) and leaf(result)['reasons'] == ['reviews_not_read']


def test_A8_a_positive_does_not_need_the_rest_of_the_list(press):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    for _ in range(100):
        press.pull.post('Ordinary.', 'review')
    press.lose('reviews', after=1)
    result = press.ends(dispatch)
    assert told(result) == COMMITTED and 'reviews' in result['observation']['unread']


def test_A8_what_was_proven_is_not_taken_back_by_not_looking(press):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    press.track(dispatch)
    press.lose('reviews')
    assert told(press.ends(dispatch)) == COMMITTED


def test_A8_what_a_receipt_names_and_is_not_there_is_not_an_absence(press):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    press.pull.reviews.clear()
    result = press.ends(dispatch, 'failed')
    assert told(result) == ('worker_completed', 'unproven', None, 'none') and leaf(result)['reasons'] == ['receipt_not_observed']


def test_A8_what_is_of_before_or_of_another_channel_is_not_the_review(press):
    number = press.pull.report('technical-review')
    shift(press.pull, number, -600)
    dispatch = press.starts()
    press.pull.report('technical-review', channel='comment')
    result = press.ends(dispatch, 'failed')
    assert told(result) == ('failed', 'unmet', False, 'none') and leaf(result)['witnesses'] == []


def test_A8_an_absence_that_was_seen_whole_is_one(press):
    dispatch = press.starts()
    press.pull.report('architectural-review')  # something else was published
    press.lose('comments')  # and not where it would be
    result = press.ends(dispatch, 'failed')
    assert told(result) == ('failed', 'unmet', False, 'none') and leaf(result)['absent'] is True


# A9: whichever transport, whatever order -------------------------------------------------------------

def test_A9_two_transports_and_any_order_come_to_the_same(press):
    dispatch = press.starts()
    press.pull.report('technical-review', [finding('RV-01')])
    press.publishes(dispatch, written())
    press.pull.post('Ordinary.', 'review')
    operation, found = press.operation(dispatch), []
    for simulated, turned in ((False, False), (True, False), (False, True), (True, True)):
        press.simulated = simulated
        if turned:
            press.pull.reviews.reverse()
        runtime = OrcaRuntime(**press.transports(), validator=press.validate, runtimes={})
        judged = runtime._by_contract(press.journal, hall_profile(press), REPO, operation, json.loads(operation['expectation']), {})
        if turned:
            press.pull.reviews.reverse()
        for record in judged['evaluation']['evidence'].values():
            record.pop('node')  # the second transport has none
        judged['evaluation'].pop('derivation')
        found.append(calm(judged))
    assert all(one == found[0] for one in found) and found[0]['confirmed']


def test_A9_only_the_publisher_writes(press):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    kept = press.journal.calls(press.operation(dispatch)['operation_id'])
    before = press.pull.calls[:]
    press.track(dispatch), press.next(), press.context(), press.run('operation', 'show', dispatch)
    press.ends(dispatch)
    asked = press.pull.calls[len(before):]
    assert asked and not [a for a in asked if {'-X', '--method', '-f', '-F', '--input'} & set(a) and a[:2] != ['api', 'graphql']]
    assert not [a for a in asked if any('mutation' in x for x in a)]
    assert len(press.posted) == 1 and press.journal.calls(press.operation(dispatch)['operation_id']) == kept


# A10: next to what there was --------------------------------------------------------------------------

def test_A10_what_goes_on_is_told_by_what_is_published_and_not_by_who_did_it(tmp_path, capsys):
    """``next`` and ``context`` see the review of anybody; only the operation asks whose it is."""
    told_by, states = [], []
    for own in (True, False):
        (path := tmp_path / str(own)).mkdir()
        press = Press(path, capsys)
        press.pull.report('implementation-report')
        dispatch, body = press.starts(), written()
        if own:
            press.publishes(dispatch, body)
        else:
            press.pull.post(body, 'review')
        told_by.append([press.next()['next'], press.context()['now'], [r['type'] for r in press.context()['records']]])
        states.append(press.ends(dispatch)['state'])
    assert told_by[0] == told_by[1] and states == ['committed', 'worker_completed']


def test_A10_a_correction_without_contract_is_judged_as_before(press):
    press.pull.report('implementation-report')
    review = press.pull.report('technical-review', [finding('RV-01')])
    dispatch = press.host.dispatch(1, 'developer')
    key, = [f['key'] for f in press.next()['findings']['items']]
    press.register(dispatch, 'correction', '--finding', key)
    press.pull.reviews.pop()
    press.deliver(dispatch, H2, 'correction-report', [proposal('RV-01')], [responds_to(review)])
    press.host.finish(dispatch)
    found = press.track(dispatch)['observation']
    assert 'evaluation' not in found and found['objective']['effects']['findings_answered'] is None


def test_the_publisher_only_comments():
    asked = []

    def post(path, payload):
        asked.append(payload)
        return {'id': 1}
    receipt = ReviewPublisher(post).publish('o/r', 1, H1, 'b')
    assert asked == [{'commit_id': H1, 'event': 'COMMENT', 'body': 'b'}]
    assert receipt['publication'] == {'repository': 'o/r', 'pr': 1, 'kind': 'review', 'number': 1, 'node': None} and 'conflict' not in receipt
    for odd in (None, [], 'x', {}):
        with pytest.raises(PublisherError):
            ReviewPublisher(lambda *_: odd).publish('o/r', 1, H1, 'b')


# F20-01: no end on what a call may still change ---------------------------------------------------

def timeout(press):
    press.after_post = lambda: (_ for _ in ()).throw(TimeoutError())


@pytest.mark.parametrize('how', [None, 'timeout', 'no_identity', 'not_found', 'not_submitted'])
def test_F20_01_a_call_that_may_have_published_is_not_given_up(press, how):
    dispatch = press.starts()
    if how == 'timeout':
        timeout(press)
    elif how == 'no_identity':
        press.answer = {'id': None}
    if how:
        press.publishes(dispatch, written())
    if how == 'not_found':
        press.pull.reviews.clear()  # answered, and its review is not where it should be
    if how == 'not_submitted':
        press.pull.reviews[-1]['state'] = 'PENDING'
    press.host.finish(dispatch)
    result = press.track(dispatch)
    assert result['state'] == 'worker_completed' and not result['observation'].get('unread')
    if how is None:
        assert press.close(dispatch, bound=('pr', PR))['state'] == 'abandoned'
        return
    closed = press.close(dispatch, code=1, bound=('pr', PR))
    assert 'may have published' in closed['message'] and ('receipt_not_submitted' in closed['message']) is (how == 'not_submitted') and press.operation(dispatch)['state'] == 'worker_completed'
    assert len(press.posted) == 1 and len(press.journal.calls(press.operation(dispatch)['operation_id'])) == 1


def test_F20_01_a_late_answer_still_settles_what_was_not_given_up(press):
    dispatch = press.starts()
    timeout(press)
    press.publishes(dispatch, written())
    press.host.finish(dispatch)
    press.close(dispatch, code=1, bound=('pr', PR))
    operation = press.operation(dispatch)
    call, = press.journal.calls(operation['operation_id'])
    number = int(press.pull.reviews[-1]['id'].partition('_')[2])
    press.journal.record_call(operation['operation_id'], call['call_id'], answer={
        'publisher': ReviewPublisher.name, 'commit': H1, 'state': 'COMMENTED',
        'publication': {'repository': REPO, 'pr': PR, 'kind': 'review', 'number': number, 'node': None}})
    assert told(press.track(dispatch)) == COMMITTED and len(press.posted) == 1


def test_F20_01_a_reservation_after_the_absence_was_judged_takes_the_failure_away(press, monkeypatch):
    """The publisher found the execution running; the worker failed; ``track`` saw nothing and the call was taken before it wrote."""
    dispatch, body = press.starts(), written()
    ready, reserve, posting, post = (threading.Event() for _ in range(4))
    begin, judged, turns = Journal.begin_call, OrcaRuntime._by_contract, []

    def held_begin(self, *args, **known):
        ready.set()
        assert reserve.wait(20)
        return begin(self, *args, **known)

    def judged_then_reserved(self, *args, **known):
        found = judged(self, *args, **known)
        turns.append(found['evaluation']['requirements'][0]['absent'])
        if len(turns) == 1:
            reserve.set()
            assert posting.wait(20)
        return found

    def held_post():
        posting.set()
        assert post.wait(20)
    monkeypatch.setattr(Journal, 'begin_call', held_begin)
    monkeypatch.setattr(OrcaRuntime, '_by_contract', judged_then_reserved)
    press.before_post = held_post
    with ThreadPoolExecutor(1) as pool:
        publishing = pool.submit(press.publishes, dispatch, body)
        try:
            assert ready.wait(20)
            during = press.ends(dispatch, 'failed')
        finally:
            reserve.set()
            post.set()
        assert publishing.result(20)['receipt']['outcome'] == 'answered'
    # Judged again once, with the call that may publish: not failed, and nothing given up.
    assert turns == [True, False] and during['state'] == 'worker_completed'
    assert told(press.track(dispatch)) == COMMITTED and len(press.posted) == 1


def test_F20_01_a_failure_recorded_first_refuses_the_reservation(press, monkeypatch):
    dispatch, body = press.starts(), written()
    ready, reserve = threading.Event(), threading.Event()
    begin = Journal.begin_call

    def held_begin(self, *args, **known):
        ready.set()
        assert reserve.wait(20)
        return begin(self, *args, **known)
    monkeypatch.setattr(Journal, 'begin_call', held_begin)
    with ThreadPoolExecutor(1) as pool:
        publishing = pool.submit(press.publishes, dispatch, body)
        try:
            assert ready.wait(20)
            assert told(press.ends(dispatch, 'failed')) == ('failed', 'unmet', False, 'none')
        finally:
            reserve.set()
        with pytest.raises(JournalError, match='not the execution in progress'):
            publishing.result(20)
    assert not press.posted and not press.journal.calls(press.operation(dispatch)['operation_id'])


def test_F20_01_what_changed_between_the_look_of_close_and_its_record_is_not_given_up(press, monkeypatch):
    dispatch = press.starts()
    press.answer = {'state': 'APPROVED'}  # answered, found, and still not its delivery: it may be given up
    press.publishes(dispatch, written())
    press.host.finish(dispatch)
    assert press.track(dispatch)['state'] == 'worker_completed'
    authority, operation = OrcaRuntime._authority, press.operation(dispatch)['operation_id']

    def then_a_doubt(self, *args, **known):
        found = authority(self, *args, **known)
        journal = press.journal
        journal.record_call(operation, journal.calls(operation)[0]['call_id'], doubt='late')
        return found
    monkeypatch.setattr(OrcaRuntime, '_authority', then_a_doubt)
    closed = press.close(dispatch, code=1, bound=('pr', PR))
    assert 'changed while it was judged' in closed['message'] and press.operation(dispatch)['state'] == 'worker_completed'
    monkeypatch.undo()
    assert press.close(dispatch, bound=('pr', PR))['state'] == 'abandoned' and len(press.posted) == 1


def test_F20_01_a_record_on_other_calls_than_the_judged_ones_is_refused(press):
    dispatch = press.starts()
    operation = press.operation(dispatch)['operation_id']
    journal = press.journal
    journal.begin_call(operation, execution=f'orca:{dispatch}', effect='e', intent={})
    with pytest.raises(StaleError):
        journal.record_observation(operation, {'x': 1}, states=('worker_completed',), revision=0)
    assert journal.get(operation)['state'] == 'submitted'
    row, revision = journal.current(operation)
    assert revision > 0 and row == journal.get(operation)
    journal.record_observation(operation, {'x': 1}, revision=revision)
    with pytest.raises(StaleError):  # nor an observation alone
        journal.record_observation(operation, {'x': 2}, revision=revision)
    assert journal.record_observation(operation, {'x': 2}, states=('worker_completed',), revision=journal.current(operation)[1])['state'] == 'worker_completed'
    with pytest.raises(StaleError):
        journal.abandon(operation, 'r', authority={}, revision=revision)
    assert journal.abandon(operation, 'r', authority={}, revision=journal.current(operation)[1])['state'] == 'abandoned'


# F20-02: what the answer says has to agree -----------------------------------------------------------

@pytest.mark.parametrize('answer, conflict', [
    ({'body': ''}, 'text'), ({'body': ['not an ACP body']}, 'text'), ({'body': None}, 'text'),
    ({'html_url': f'https://github.com/{REPO}/pull/{PR + 1}#pullrequestreview-{{n}}'}, 'target'),
    ({'pull_request_url': f'https://api.github.com/repos/o/r/pulls/{PR}'}, 'target'),
    ({'pull_request_url': 'somewhere'}, 'locator'), ({'html_url': 7}, 'locator'),
    ({'html_url': f'https://github.com/{REPO}/pull/{PR}#pullrequestreview-{{m}}'}, 'identity'),
    ({'node_id': ''}, 'node'), ({'commit_id': ''}, 'commit'), ({'state': 5}, 'state')])
def test_F20_02_an_answer_that_contradicts_itself_or_the_call_confirms_nothing(press, answer, conflict):
    """F20-08: of a review whose answer does not agree on where it is, it is not known which one was made."""
    dispatch, number = press.starts(), press.pull._number + 1
    press.answer = {k: v.format(n=number, m=number + 1) if isinstance(v, str) else v for k, v in answer.items()}
    press.publishes(dispatch, written())
    call, = press.journal.calls(press.operation(dispatch)['operation_id'])
    assert conflict in call['answer']['conflict'] and 'not an ACP body' not in json.dumps(call)
    result = press.ends(dispatch)
    assert told(result) == ('worker_completed', 'unproven', None, 'associated') and 'receipt_in_conflict' in leaf(result)['reasons']
    if conflict in ('text', 'commit', 'state'):  # it was found, and says something else
        assert len(press.posted) == 1 and press.close(dispatch, bound=('pr', PR))['state'] == 'abandoned'
    else:
        assert 'receipt_identity_in_conflict' in press.close(dispatch, code=1, bound=('pr', PR))['message']
        assert len(press.posted) == 1 and press.operation(dispatch)['state'] == 'worker_completed'


@pytest.mark.parametrize('left_out', [(), ('node_id',), ('commit_id', 'state', 'body', 'html_url', 'pull_request_url', 'submitted_at')])
def test_F20_02_what_it_leaves_out_is_only_not_known(press, left_out):
    dispatch = press.starts()
    press.answer = dict.fromkeys(left_out, OMITTED)
    press.publishes(dispatch, written())
    assert told(press.ends(dispatch)) == COMMITTED


# F20-03: the PR not read -------------------------------------------------------------------------

def unavailable(*args, **known):
    raise GitHubError('HTTP 502')


@pytest.mark.parametrize('liveness, state, worker', [('exited', 'worker_completed', 'ended'), ('unverifiable', 'submitted', 'unknown')])
def test_F20_03_without_the_pr_the_end_is_kept_and_nothing_is_concluded(press, monkeypatch, liveness, state, worker):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    with monkeypatch.context() as down:
        down.setattr(GitHub, 'pull_request_state', unavailable)
        result = press.ends(dispatch, 'failed', liveness)
        assert (result['state'], result['observation']['worker']['status']) == (state, worker)
        assert leaf(result)['satisfaction'] is None and leaf(result)['absent'] is False and 'reviews' in result['observation']['unread']
        assert [c['unresolved'] for c in result['observation']['calls']] == ['receipt_not_observed']
        if worker == 'ended':
            assert 'not all was read' in press.close(dispatch, code=1, bound=('pr', PR))['message']
    press.host.finish(dispatch, 'failed')
    assert told(press.track(dispatch)) == COMMITTED and len(press.posted) == 1


def test_F20_03_what_was_proven_stays_while_the_pr_is_not_read(press, monkeypatch):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    assert leaf(press.track(dispatch))['satisfaction'] is True
    monkeypatch.setattr(GitHub, 'pull_request_state', unavailable)
    assert told(press.ends(dispatch)) == COMMITTED


def test_F20_03_only_a_reading_that_fails_is_a_gap(press, monkeypatch):
    dispatch = press.starts()
    monkeypatch.setattr(GitHub, 'pull_request_state', lambda *args: (_ for _ in ()).throw(KeyError('x')))
    with pytest.raises(KeyError):
        OrcaRuntime(**press.transports(), validator=press.validate, runtimes={}).track(
            press.journal, hall_profile(press), press.operation(dispatch))


# Stabilization of acc3ccb: each test names the rows of its matrix ------------------------------------

def nested(press, change):
    """``change`` runs once, inside the first record of an observation, before it is written."""
    real, done = Journal.record_observation, []

    def record(self, *args, **known):
        if not done:
            done.append(True)
            change()
        return real(self, *args, **known)
    return record


@pytest.mark.parametrize('simulated', [False, True], ids=['gh', 'simulated'])
@pytest.mark.parametrize('published', [True, False])
def test_M03_F20_04_an_end_told_of_another_run_or_task_ends_nothing(press, simulated, published):
    press.simulated = simulated
    dispatch = press.starts()
    if published:
        press.publishes(dispatch, written())
    told_of = press.host.workers[dispatch]['dispatch']
    for key, other in (('runId', 'run_2'), ('taskId', 'task_other')):
        was = told_of[key]
        told_of[key] = other
        result = press.ends(dispatch, 'failed' if not published else 'succeeded')
        assert (result['state'], result['observation']['worker']['status']) == ('submitted', 'unknown')
        assert result['observation']['worker']['identity'] == 'another_execution'
        assert leaf(result)['satisfaction'] is (True if published else False)  # the review is a fact of its own
        assert press.publishes(dispatch, written())['status'] in ('denied', 'submitted') and len(press.posted) == int(published)
        told_of[key] = was
    final = press.ends(dispatch, 'succeeded' if published else 'failed')
    assert told(final) == (COMMITTED if published else ('failed', 'unmet', False, 'none')) and 'identity' not in final['observation']['worker']


def test_M03_F20_04_an_orca_that_does_not_answer_is_not_another_execution(press):
    dispatch = press.starts()
    press.broken['orca'] = OrcaError('down')
    result = press.track(dispatch)
    assert result['observation']['worker'] == {**result['observation']['worker'], 'status': 'unknown', 'identity': 'unavailable'}


@pytest.mark.parametrize('field, conflict', [('node_id', 'node'), ('commit_id', 'commit'), ('state', 'state'), ('body', 'text'),
                                             ('html_url', 'locator')])
@pytest.mark.parametrize('how', ['null', 'left_out'])
def test_M07_F20_02b_null_is_said_and_left_out_is_not(press, field, conflict, how):
    dispatch = press.starts()
    press.answer = {field: None if how == 'null' else OMITTED}
    press.publishes(dispatch, written())
    call, = press.journal.calls(press.operation(dispatch)['operation_id'])
    result = press.ends(dispatch)
    if how == 'left_out':
        assert 'conflict' not in call['answer'] and told(result) == COMMITTED
    else:
        assert conflict in call['answer']['conflict'] and told(result) == ('worker_completed', 'unproven', None, 'associated')
    assert len(press.posted) == 1


def links(html=None, pull=None):
    return {'_links': {'html': {'href': html}, 'pull_request': {'href': pull}}}


@pytest.mark.parametrize('answer, conflict', [
    (lambda n: links(f'https://github.com/{REPO}/pull/{PR}#pullrequestreview-{n}', f'https://api.github.com/repos/{REPO}/pulls/{PR}'), None),
    (lambda n: links(f'https://github.com/{REPO}/pull/{PR + 1}#pullrequestreview-{n}', f'https://api.github.com/repos/{REPO}/pulls/{PR}'), 'target'),
    (lambda n: links(f'https://github.com/{REPO}/pull/{PR}#pullrequestreview-{n}', f'https://api.github.com/repos/{REPO}/pulls/{PR + 1}'), 'target'),
    (lambda n: links(f'https://github.com/{REPO}/pull/{PR}#pullrequestreview-{n + 1}', f'https://api.github.com/repos/{REPO}/pulls/{PR}'), 'identity'),
    (lambda n: links('elsewhere', f'https://api.github.com/repos/{REPO}/pulls/{PR}'), 'locator'),
    (lambda n: {'_links': 'x'}, 'locator'),
    (lambda n: {'_links': {'html': 'x'}}, 'locator')])
def test_M08_M09_F20_02b_every_locator_agrees_with_the_others_and_the_call(press, answer, conflict):
    dispatch = press.starts()
    press.answer = answer(press.pull._number + 1)
    press.publishes(dispatch, written())
    call, = press.journal.calls(press.operation(dispatch)['operation_id'])
    if conflict is None:
        assert 'conflict' not in call['answer'] and told(press.ends(dispatch)) == COMMITTED
    else:
        assert conflict in call['answer']['conflict'] and told(press.ends(dispatch))[3] == 'associated'


def test_M09_F20_02b_a_date_that_is_no_date_is_not_kept(press):
    dispatch, body = press.starts(), written()
    press.answer = {'submitted_at': body}
    press.publishes(dispatch, body)
    operation = press.operation(dispatch)['operation_id']
    call, = press.journal.calls(operation)
    assert call['answer']['diagnostics'] == {'submitted_at': None, 'submitted_at_invalid': True}
    press.ends(dispatch)
    assert 'Synthetic example' not in json.dumps([press.journal.events(operation), press.operation(dispatch)])


@pytest.mark.parametrize('number', [2 ** 63, 2 ** 70])
def test_M09_F20_02b_a_number_no_reading_could_have_is_no_identity(press, number):
    dispatch = press.starts()
    press.answer = {'id': number}
    assert press.publishes(dispatch, written())['receipt']['doubts'] == ['PublisherError'] and len(press.posted) == 1


def test_M10_F20_02b_what_was_asked_and_what_was_answered_are_kept_apart(press):
    dispatch = press.starts()
    press.answer = {'commit_id': H3}
    press.publishes(dispatch, written())
    call, = press.journal.calls(press.operation(dispatch)['operation_id'])
    assert (call['intent']['head'], call['answer']['commit'], call['answer']['conflict']) == (H1, H3, ['commit'])
    result = press.ends(dispatch)
    assert told(result)[3] == 'associated' and {'another_commit', 'receipt_in_conflict'} <= set(leaf(result)['reasons'])


@pytest.mark.parametrize('how, why', [('node', 'receipt_of_another_node'), ('date', 'receipt_submission_unknown'),
                                      ('before', 'receipt_before_the_execution'), ('twin', 'receipt_ambiguous')])
def test_M12_F20_01b_a_review_that_is_not_surely_the_one_of_the_receipt_is_not_given_up(press, how, why):
    dispatch = press.starts()
    if how == 'node':
        press.answer = {'node_id': 'PRR_other'}
    press.publishes(dispatch, written())
    review = press.pull.reviews[-1]
    if how == 'date':
        review['submittedAt'] = None
    elif how == 'before':
        review['submittedAt'] = '2000-01-01T00:00:00Z'
    elif how == 'twin':
        press.pull.reviews.append({**review, 'id': f'{review["id"]}x', 'fullDatabaseId': review['id'].partition('_')[2]})
    press.host.finish(dispatch)
    result = press.track(dispatch)
    # Two with one number leave the list in doubt as well: either refuses it.
    assert result['state'] == 'worker_completed' and bool(result['observation'].get('unread')) is (how == 'twin')
    assert [c['unresolved'] for c in result['observation']['calls']] == [why]
    closed = press.close(dispatch, code=1, bound=('pr', PR))
    assert (why if how != 'twin' else 'not all was read') in closed['message'] and press.operation(dispatch)['state'] == 'worker_completed' and len(press.posted) == 1


def test_M16_F20_07_an_older_reading_does_not_settle_over_a_newer_one(press, monkeypatch):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    press.host.finish(dispatch)

    def newer():
        monkeypatch.setattr(Journal, 'record_observation', real)
        press.pull.reviews[-1].update(body=written(limitations=['Another.']), includesCreatedEdit=True)
        assert press.track(dispatch)['state'] == 'worker_completed'
    real = Journal.record_observation
    monkeypatch.setattr(Journal, 'record_observation', nested(press, newer))
    result = press.track(dispatch)  # it read the review before it was edited, and judged it committed
    assert result['state'] == 'worker_completed' and leaf(result)['satisfaction'] is None
    assert press.operation(dispatch)['state'] == 'worker_completed' and len(press.posted) == 1


def test_M17R_F20_07_close_does_not_give_up_on_what_another_reading_changed(press, monkeypatch):
    dispatch = press.starts()
    press.answer = {'state': 'APPROVED'}  # found, and not proven: it may be given up
    press.publishes(dispatch, written())
    press.host.finish(dispatch)
    assert press.track(dispatch)['state'] == 'worker_completed'
    authority, seen = OrcaRuntime._authority, []

    def then_gone(self, *args, **known):
        found = authority(self, *args, **known)
        if not seen:
            seen.append(press.pull.reviews.pop())
            press.track(dispatch)
        return found
    monkeypatch.setattr(OrcaRuntime, '_authority', then_gone)
    closed = press.close(dispatch, code=1, bound=('pr', PR))
    assert 'changed while it was judged' in closed['message']
    kept = json.loads(press.operation(dispatch)['observation'])
    assert press.operation(dispatch)['state'] == 'worker_completed' and kept['calls'][0]['unresolved'] == 'receipt_not_observed'
    monkeypatch.undo()
    assert 'may have published' in press.close(dispatch, code=1, bound=('pr', PR))['message'] and len(press.posted) == 1


def test_M18_F20_07_a_reading_of_before_the_end_does_not_reopen_it(press, monkeypatch):
    dispatch = press.starts()
    press.publishes(dispatch, written())

    def ended_meanwhile():
        monkeypatch.setattr(Journal, 'record_observation', real)
        assert press.ends(dispatch)['state'] == 'committed'
    real = Journal.record_observation
    monkeypatch.setattr(Journal, 'record_observation', nested(press, ended_meanwhile))
    result = press.track(dispatch)  # it saw the worker running
    assert result['state'] == 'committed' and result['observation']['worker']['status'] == 'ended'
    assert press.track(dispatch) == result


@pytest.mark.parametrize('whose', ['mine', 'another'])
def test_M20_F20_05_two_versions_of_the_proven_review_put_it_in_doubt(press, whose):
    dispatch = press.starts()
    if whose == 'another':
        press.pull.report('technical-review')
    press.publishes(dispatch, written())
    assert leaf(press.track(dispatch))['satisfaction'] is True
    one = press.pull.reviews[-1 if whose == 'mine' else 0]
    press.pull.reviews.append({**one, 'body': 'Another text.'})  # the same node, told twice
    result = press.ends(dispatch)
    if whose == 'another':  # what is said of another review takes nothing from this one
        assert told(result) == COMMITTED
        return
    assert told(result)[:3] == ('worker_completed', 'unproven', None)
    assert 'conflicting_versions' in {a['why'] for a in leaf(result)['against']}
    press.pull.reviews.pop()
    assert told(press.track(dispatch)) == COMMITTED and len(press.posted) == 1


@pytest.mark.parametrize('edited', [True, False])
def test_M21_F20_05_what_is_seen_of_the_proven_review_counts_even_if_a_page_fails(press, edited):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    assert leaf(press.track(dispatch))['satisfaction'] is True
    if edited:
        press.pull.reviews[-1].update(body='No report any more.', includesCreatedEdit=True)
    for _ in range(100):
        press.pull.post('Ordinary.', 'review')
    press.lose('reviews', after=1)
    result = press.ends(dispatch)
    assert 'reviews' in result['observation']['unread']
    if not edited:
        assert told(result) == COMMITTED
        return
    assert told(result)[:3] == ('worker_completed', 'unproven', None)
    assert {'another_text', 'edited'} <= {a['why'] for a in leaf(result)['against']}


def test_M22_F20_06_what_was_proven_keeps_its_version_next_to_the_one_of_now(press):
    dispatch, body = press.starts(), written()
    press.publishes(dispatch, body)
    first = leaf(press.track(dispatch))['evidence'][0]
    review = press.pull.reviews[-1]
    review.update(body=(other := written(limitations=['Another.'])), includesCreatedEdit=True)
    for _ in range(2):  # and again, by another process
        result = press.track(dispatch)
        records = result['observation']['evaluation']['evidence']
        versions = {ref: record['version'] for ref, record in records.items()}
        now, = set(versions) - {first}
        assert versions == {first: version_of(body), now: version_of(other)}
        proven, = [w for w in leaf(result)['witnesses'] if w.get('proven')]
        assert proven['ref'] == first and records[first]['report'] != records[next(r for r in records if r != first)]['report']
    review.update(body=body, includesCreatedEdit=False)
    assert told(press.ends(dispatch)) == COMMITTED and leaf(press.track(dispatch))['evidence'] == [first]


def answering_for(press, monkeypatch, how):
    """``gh pr view`` of the PR answers of another one, or what no JSON is."""
    gh = press.gh

    def told(args):
        answer = gh(args)
        if args[1:4] == ['pr', 'view', str(PR)] and 'headRefOid' in args[-1]:
            if how == 'json':
                return 'not json'
            changed = json.loads(answer)
            if how == 'pr':
                changed.update(number=PR + 1, url=f'https://github.com/{REPO}/pull/{PR + 1}')
            else:
                changed.update(url=f'https://github.com/o/r/pull/{PR}')
            return json.dumps(changed)
        return answer
    monkeypatch.setattr(press, 'gh', told)


@pytest.mark.parametrize('simulated', [False, True], ids=['gh', 'simulated'])
@pytest.mark.parametrize('how', ['pr', 'repository', 'json'])
@pytest.mark.parametrize('proven', [True, False])
def test_M24_F20_03b_an_answer_about_something_else_settles_nothing(press, monkeypatch, simulated, how, proven):
    press.simulated = simulated
    dispatch = press.starts()
    press.publishes(dispatch, written())
    if proven:
        assert leaf(press.track(dispatch))['satisfaction'] is True
    with monkeypatch.context() as wrong:
        answering_for(press, wrong, how)
        result = press.ends(dispatch)
        assert result['state'] == 'worker_completed' and result['observation']['worker']['status'] == 'ended'
        assert leaf(result)['satisfaction'] is (True if proven else None) and any('not about' in n or 'invalid JSON' in n
                                                                                   for n in result['observation']['notes'])
    assert told(press.track(dispatch)) == COMMITTED and len(press.posted) == 1


def test_M17R_F20_07_close_does_not_give_up_on_a_reading_newer_than_its_own(press, monkeypatch):
    """Between the ``track`` of ``close`` and its decision, another reading is recorded."""
    dispatch = press.starts()
    press.answer = {'state': 'APPROVED'}
    press.publishes(dispatch, written())
    press.host.finish(dispatch)
    track, seen = OrcaRuntime.track, []

    def then_another(self, *args, **known):
        found = track(self, *args, **known)
        if not seen:
            seen.append(press.pull.reviews.pop())
            monkeypatch.setattr(OrcaRuntime, 'track', track)
            press.track(dispatch)
        return found
    monkeypatch.setattr(OrcaRuntime, 'track', then_another)
    assert 'observed again meanwhile' in press.close(dispatch, code=1, bound=('pr', PR))['message']
    assert press.operation(dispatch)['state'] == 'worker_completed' and len(press.posted) == 1


def test_M21_F20_05_a_proven_review_no_longer_accepted_is_in_doubt(press):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    assert leaf(press.track(dispatch))['satisfaction'] is True
    press.validate = lambda report: False
    result = press.ends(dispatch)
    assert told(result)[:3] == ('worker_completed', 'unproven', None) and 'not_accepted' in {a['why'] for a in leaf(result)['against']}


def test_M20_F20_05_another_node_with_its_number_is_not_the_proven_review(press):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    assert leaf(press.track(dispatch))['satisfaction'] is True
    review = press.pull.reviews[-1]
    review.update(fullDatabaseId=review['id'].partition('_')[2], id='PRR_other')  # the same number, and another object
    result = press.ends(dispatch)
    assert result['state'] == 'worker_completed' and leaf(result)['satisfaction'] is None
    assert result['observation']['calls'][0]['unresolved'] == 'receipt_of_another_node'


def test_M20_F20_05_what_another_node_says_is_not_said_of_the_proven_review(press):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    assert leaf(press.track(dispatch))['satisfaction'] is True
    review = press.pull.reviews[-1]
    review.update(fullDatabaseId=review['id'].partition('_')[2], id='PRR_other', body='Ordinary.')
    whys = {a['why'] for a in leaf(press.ends(dispatch))['against']}
    assert 'identity_contradicted' in whys and 'another_text' not in whys  # F20-10


# Revalidation of bf4578d: each test names its finding --------------------------------------------------

@pytest.mark.parametrize('answer, committed', [
    ({'_links': {}}, True),  # a locator left out is only not known
    ({'_links': {'html': {'href': f'https://github.com/{REPO}/pull/{PR}#pullrequestreview-{{n}}'}}}, True),
    ({'_links': {'html': {}}}, False), ({'_links': {'pull_request': {}}}, False),  # there, and without its value
    ({'_links': {'html': {'href': None}}}, False), ({'_links': {'pull_request': {'href': ''}}}, False),
    ({'_links': {'html': {}}, 'html_url': f'https://github.com/{REPO}/pull/{PR}#pullrequestreview-{{n}}'}, False),
    ({'node_id': 'PRR_other'}, False)])
def test_F20_08_every_locator_that_is_there_has_to_say_where(press, answer, committed):
    dispatch, number = press.starts(), press.pull._number + 1
    press.answer = json.loads(json.dumps(answer).replace('{n}', str(number)))
    press.publishes(dispatch, written())
    result = press.ends(dispatch)
    assert len(press.posted) == 1
    if committed:
        assert told(result) == COMMITTED
        return
    assert told(result)[:3] == ('worker_completed', 'unproven', None)
    why = result['observation']['calls'][0]['unresolved']
    assert why in ('receipt_identity_in_conflict', 'receipt_of_another_node')
    assert why in press.close(dispatch, code=1, bound=('pr', PR))['message'] and press.operation(dispatch)['state'] == 'worker_completed'


def another_pr(press, monkeypatch, after=0, how='pr'):
    """The list of reviews says, from page ``after`` on, that it is of another PR, or is no answer, or of no PR."""
    if press.simulated:
        from dataclasses import replace
        from test_acquisition import SimulatedGitHub
        real = SimulatedGitHub.publications

        def told(self, repository, number):
            found = real(self, repository, number)
            return replace(found, lists=tuple(replace(x, about=(REPO, PR + 1)) if x.coverage.scope == 'reviews' else x
                                              for x in found.lists))
        monkeypatch.setattr(SimulatedGitHub, 'publications', told)
        return
    read = press.pull.published

    def told(asked, size=100):
        answer = json.loads(read(asked, size))
        if ' reviews(' in asked['query'] and int(asked.get('after', 'page:0').partition(':')[2]) >= after * size:
            if how == 'json':
                return '{'
            if how == 'empty':
                answer['data']['repository']['pullRequest'] = None
            else:
                answer['data']['repository']['pullRequest']['number'] = PR + 1
        return json.dumps(answer)
    press.pull.published = told


@pytest.mark.parametrize('simulated, how', [(False, 'pr'), (False, 'json'), (False, 'empty'), (True, 'pr')])
@pytest.mark.parametrize('proven', [True, False])
def test_F20_09_a_list_of_reviews_of_another_pr_settles_nothing(press, monkeypatch, simulated, how, proven):
    press.simulated = simulated
    dispatch = press.starts()
    press.publishes(dispatch, written())
    if proven:
        assert leaf(press.track(dispatch))['satisfaction'] is True
    with monkeypatch.context() as wrong:
        another_pr(press, wrong, how=how)
        result = press.ends(dispatch, 'succeeded' if proven else 'failed')
        assert result['state'] == 'worker_completed' and result['observation']['worker']['status'] == 'ended'
        said = {'pr': 'not about', 'json': 'invalid JSON', 'empty': 'of no PR'}[how]
        assert 'reviews' in result['observation']['unread'] and any(said in n for n in result['observation']['notes'])
    if not simulated:
        press.recover()
    assert told(press.track(dispatch)) == COMMITTED and len(press.posted) == 1  # it was there all along


def test_F20_09_a_list_that_failed_with_errors_is_an_outage(press):
    """GitHub saying that it failed is not an answer of something else: a proof stays, as it did."""
    dispatch = press.starts()
    press.publishes(dispatch, written())
    assert leaf(press.track(dispatch))['satisfaction'] is True
    read = press.pull.published
    press.pull.published = lambda asked, size=100: (json.dumps({'errors': [{'message': 'x'}]}) if ' reviews(' in asked['query']
                                                     else read(asked, size))
    assert told(press.ends(dispatch)) == COMMITTED and len(press.posted) == 1


def test_F20_09_a_later_page_of_another_pr_keeps_what_came_before_and_settles_nothing(press, monkeypatch):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    for _ in range(150):
        press.pull.post('Ordinary.', 'review')
    assert leaf(press.track(dispatch))['satisfaction'] is True
    another_pr(press, monkeypatch, after=1)
    result = press.ends(dispatch)
    assert result['state'] == 'worker_completed' and leaf(result)['satisfaction'] is True  # the proof is read on the first page
    press.recover()
    assert told(press.track(dispatch)) == COMMITTED and len(press.posted) == 1


@pytest.mark.parametrize('change', ['dispatch', 'run'])
def test_F20_09_a_record_of_orca_of_another_dispatch_or_in_no_form_is_no_end(press, change):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    press.lose('reviews')
    assert press.ends(dispatch)['observation']['worker']['status'] == 'ended'
    press.recover()
    record = press.host.workers[dispatch]
    was = dict(record['dispatch'])
    if change == 'dispatch':
        record['dispatch']['id'] = 'ctx_another'
    else:  # a record without its run
        del record['dispatch']['runId']
    result = press.track(dispatch)
    assert (result['state'], result['observation']['worker']['status']) == ('worker_completed', 'unknown')
    assert result['observation']['worker']['identity'] == 'another_execution'
    record['dispatch'] = was
    assert told(press.track(dispatch)) == COMMITTED and len(press.posted) == 1


@pytest.mark.parametrize('complete', [True, False])
def test_F20_10_the_node_of_the_proven_review_is_it_without_its_number(press, complete):
    dispatch, body = press.starts(), written()
    press.publishes(dispatch, body)
    first = leaf(press.track(dispatch))['evidence'][0]
    review = press.pull.reviews[0]
    review.update(fullDatabaseId=None, body=written(limitations=['Different revision.']), includesCreatedEdit=True)
    if not complete:
        for _ in range(100):
            press.pull.post('Ordinary.', 'review')
        press.lose('reviews', after=1)
    result = press.ends(dispatch)
    assert result['state'] == 'worker_completed' and leaf(result)['satisfaction'] is None
    assert {'another_text', 'edited'} <= {a['why'] for a in leaf(result)['against']}
    records = result['observation']['evaluation']['evidence']
    assert records[first]['version'] == version_of(body) and first in leaf(result)['evidence']


def test_F20_10_a_review_that_has_the_number_of_the_proven_one_and_another_node_is_no_word_of_it(press):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    assert leaf(press.track(dispatch))['satisfaction'] is True
    review = press.pull.reviews[0]
    review.update(fullDatabaseId=review['id'].partition('_')[2], id='PRR_other', body='Ordinary.', includesCreatedEdit=True)
    against = {a['why'] for a in leaf(press.ends(dispatch))['against']}
    assert 'identity_contradicted' in against and not {'another_text', 'edited'} & against


def frozen(press, dispatch, change):
    """The contract recorded for the operation, changed in the journal as no registration would."""
    operation = press.operation(dispatch)
    expectation = json.loads(operation['expectation'])
    change(expectation)
    with press.journal.transaction() as connection:
        connection.execute('update operations set expectation=? where operation_id=?', (json.dumps(expectation), operation['operation_id']))


def redigested(contract, **binding):
    contract['binding'] = {**contract['binding'], **binding}
    contract['digest'] = digest(contract)


@pytest.mark.parametrize('called', [False, True])
@pytest.mark.parametrize('change, why', [
    (lambda e: e.update(contract=None), 'contract_form_not_supported'),
    (lambda e: e.update(contract='dev.technical-review@1'), 'contract_form_not_supported'),
    (lambda e: e['contract'].pop('binding'), 'contract_altered'),
    (lambda e: (e['contract'].pop('binding'), e['contract'].update(digest=digest(e['contract']))), 'contract_not_bound'),
    (lambda e: redigested(e['contract'], pr=str(PR)), 'binding_not_supported'),
    (lambda e: redigested(e['contract'], snapshot={'head': H1}), 'binding_not_supported'),
    (lambda e: redigested(e['contract'], repository=None), 'binding_not_supported')])
def test_F20_11_a_contract_that_cannot_be_judged_settles_nothing_and_publishes_nothing(press, change, why, called):
    dispatch, body = press.starts(), written()
    if called:
        press.publishes(dispatch, body)
    frozen(press, dispatch, change)
    result = press.ends(dispatch, 'failed')
    evaluation = result['observation']['evaluation']
    assert (result['state'], evaluation['unsupported'], evaluation['satisfaction']) == ('worker_completed', why, None)
    assert result['observation']['worker']['status'] == 'ended'
    assert [c['unresolved'] for c in result['observation'].get('calls', [])] == ([why] if called else [])
    shown = press.run('operation', 'show', dispatch)
    assert shown['state'] == 'worker_completed' and json.loads(json.dumps(shown)).__contains__('observation')
    assert shown['observation']['evaluation']['unsupported'] == why
    refused = press.publishes(dispatch, body)
    assert refused['status'] == 'denied' and len(press.posted) == int(called)
    assert len(press.journal.calls(press.operation(dispatch)['operation_id'])) == int(called)
    if called:
        assert why in press.close(dispatch, code=1, bound=('pr', PR))['message']


# The integrity batch of 257ed8f: one meaning for each answer at the adapter, and one decision before a terminal --------

def answered(change, *, page='first', errors=False, reviews=0):
    """What the adapter makes of the reviews of a PR whose answer for ``page`` is changed by ``change``."""
    pull = PullRequest(H1, BASE)
    for _ in range(reviews):
        pull.post('Ordinary review.', 'review')
    original = pull.published

    def published(asked, size=100):
        data = json.loads(original(asked, size))
        if ' reviews(' in asked['query'] and ('later' if asked.get('after') else 'first') == page:
            change(data['data']['repository'], data['data']['repository']['pullRequest'],
                   data['data']['repository']['pullRequest']['reviews'])
            if errors:
                data['errors'] = [{'message': 'partial'}]
        return json.dumps(data)

    pull.published = published
    return GitHub(runner=pull.gh).publications(REPO, PR).of(REPO, PR)


def AS_TOLD(repo, pull, reviews):
    return None


@pytest.mark.parametrize('page, reviews', [('first', 0), ('later', 105)])
@pytest.mark.parametrize('change, integrity', [
    (lambda repo, pull, reviews: pull.update(number=str(PR)), True),
    (lambda repo, pull, reviews: pull.update(number=True), True),
    (lambda repo, pull, reviews: repo.update(nameWithOwner=7), True),
    (lambda repo, pull, reviews: pull.pop('number'), True),  # an answer without errors has to say of which PR it is
    (lambda repo, pull, reviews: reviews.update(nodes='x'), True),
    (lambda repo, pull, reviews: reviews['pageInfo'].update(hasNextPage='yes'), True),
    (lambda repo, pull, reviews: reviews['pageInfo'].update(hasNextPage=True, endCursor=''), True),
    (lambda repo, pull, reviews: reviews['pageInfo'].update(endCursor=3), True),
    (lambda repo, pull, reviews: reviews.update(totalCount=1.5), True),
    (lambda repo, pull, reviews: pull.update(baseRefOid=''), True),
    (lambda repo, pull, reviews: reviews.pop('totalCount'), False),  # not told is not known, and no answer of another form
    (lambda repo, pull, reviews: reviews.pop('nodes'), False),
    (lambda repo, pull, reviews: pull.update(headRefOid=None), False),
    (AS_TOLD, False)])
def test_G1_G2_a_page_in_no_form_is_integrity_and_one_that_leaves_out_is_partial(change, integrity, page, reviews):
    published = answered(change, page=page, reviews=reviews)
    assert bool(published.integrity) is integrity, published.describe()
    assert ('reviews' in published.missing) is (change is not AS_TOLD), published.describe()
    if integrity and page == 'later':  # what the first page told, of the same PR, still counts
        assert next(x for x in published.lists if x.coverage.scope == 'reviews').coverage.read >= 100


@pytest.mark.parametrize('change', [
    lambda repo, pull, reviews: pull.pop('number'),
    lambda repo, pull, reviews: reviews['pageInfo'].update(hasNextPage=True, endCursor=None)])
def test_G3_an_answer_with_errors_that_leaves_out_stays_partial(change):
    published = answered(change, errors=True)
    assert published.integrity is None and 'reviews' in published.missing


@pytest.mark.parametrize('head, base, wrong', [
    (H1, BASE, False), (None, BASE, False), (H1, None, False),  # not told stays not known
    ([H1], BASE, True), (H1, {'value': BASE}, True), ('', BASE, True), (H1, 1, True)])
def test_G4_revisions_of_a_pr_are_checked_before_they_are_compared(head, base, wrong):
    from sawe_orca.github import GitHubMismatch, identified
    pull = {'number': PR, 'url': f'https://github.com/{REPO}/pull/{PR}', 'headRefOid': head, 'baseRefOid': base}
    if wrong:
        with pytest.raises(GitHubMismatch, match='in no form a revision has'):
            identified(pull, REPO, PR)
    else:
        assert identified(pull, REPO, PR) is pull


@pytest.mark.parametrize('raw, kind', [
    ('{', 'mismatch'), (json.dumps([]), 'mismatch'), (json.dumps({'ok': True, 'result': []}), 'mismatch'),
    (json.dumps({'result': {}}), 'mismatch'), (json.dumps({'ok': 'true', 'result': {}}), 'mismatch'),
    (json.dumps({'ok': False}), 'error'), (json.dumps({'ok': False, 'error': {'code': 'busy'}}), 'error'),
    (json.dumps({'ok': True, 'result': {'app': {'running': True}}}), 'answer')])
def test_O1_an_envelope_in_no_form_is_integrity_and_an_explicit_error_is_not(raw, kind):
    from sawe_orca.orca import Orca, OrcaMismatch
    orca = Orca(runner=lambda args: raw)
    if kind == 'answer':
        assert orca.status()['app']['running'] is True
        return
    with pytest.raises(OrcaError) as raised:
        orca.status()
    assert isinstance(raised.value, OrcaMismatch) is (kind == 'mismatch')
    assert raised.value.code == ('busy' if 'busy' in raw else None)


def judged(*, ended=True, claimed='succeeded', satisfied=True, absent=False, **left):
    from sawe.managed import assess
    evaluation = {'requirements': [{'id': LEAF, 'satisfaction': satisfied, 'absent': absent}],
                  'impeded_by': [] if satisfied else [LEAF], 'satisfaction': satisfied}
    return {**assess(ended=ended, claimed=claimed, evaluation=evaluation, confirmed=['r'] if satisfied else [],
                     associated=(), consistent=()), **left}


PENDING_CALL = {'calls': [{'call_id': 'c1', 'unresolved': 'no_receipt_identity'}]}


@pytest.mark.parametrize('action, state, observation, accepted, expected', [
    ('observe', 'submitted', judged(), True, ('committed', None)),
    ('observe', 'submitted', judged(), False, ('worker_completed', None)),
    ('observe', 'submitted', judged(integrity='of PR #2'), True, ('worker_completed', 'of PR #2')),
    ('observe', 'submitted', judged(ended=None), True, ('submitted', None)),
    ('observe', 'submitted', judged(ended=None, integrity='x'), True, ('submitted', None)),
    ('observe', 'submitted', judged(satisfied=False, absent=True, claimed='failed'), True, ('failed', None)),
    ('observe', 'submitted', judged(satisfied=False, absent=True, claimed='failed', integrity='x'), True, ('worker_completed', 'x')),
    ('observe', 'submitted', judged(satisfied=False, absent=True, claimed='failed', **PENDING_CALL), True,
     ('worker_completed', 'a call may have published what nobody identified yet: c1 (no_receipt_identity)')),
    ('observe', 'submitted', judged(satisfied=None, claimed='failed'), True, ('worker_completed', None)),
    ('observe', 'committed', judged(integrity='x'), True, ('committed', None)),  # what was settled is history
    ('abandon', 'worker_completed', judged(satisfied=None), True, ('abandoned', None)),
    ('abandon', 'worker_completed', judged(satisfied=None, unread={'reviews': 'HTTP 502'}), True,
     ('worker_completed', 'not all was read: reviews: HTTP 502')),
    ('abandon', 'worker_completed', judged(satisfied=None, **PENDING_CALL), True,
     ('worker_completed', 'a call may have published what nobody identified yet: c1 (no_receipt_identity)')),
    ('abandon', 'worker_completed', judged(satisfied=None, integrity='x'), True,
     ('worker_completed', 'an answer was of something else, or in no form: x')),
    ('abandon', 'worker_completed', judged(ended=None, satisfied=None), True,
     ('worker_completed', 'it is worker_completed and its worker is unknown')),
    ('abandon', 'submitted', judged(satisfied=None), True, ('submitted', 'it is submitted and its worker is ended')),
    ('abandon', 'committed', judged(), True, ('committed', 'it is committed and its worker is ended'))])
def test_P1_one_decision_before_any_terminal(action, state, observation, accepted, expected):
    from sawe.managed import admitted
    assert admitted(action, state, observation, accepted=accepted) == expected


def test_P1_an_unknown_decision_is_refused():
    from sawe.managed import admitted
    with pytest.raises(ValueError, match='unknown action'):
        admitted('commit', 'submitted', judged())


@pytest.mark.parametrize('broken', ['reviews', 'pr_state', 'worker'])
def test_P1_close_refuses_on_the_same_decision_and_recovery_proves_with_one_post(press, broken):
    """An answer in no form, while the worker is seen to have ended: nothing is abandoned, and what is read again commits."""
    dispatch = press.starts()
    press.publishes(dispatch, written())
    if broken == 'worker':  # its end was seen; an envelope in no form does not say it again
        press.lose('reviews')
        press.ends(dispatch)
        press.recover()
        original, press.orca = press.orca, lambda args: '{'
    elif broken == 'reviews':
        original = press.pull.published
        press.pull.published = lambda asked, size=100: json.dumps(
            {'data': {'repository': {'nameWithOwner': {}, 'pullRequest': json.loads(original(asked, size))['data']['repository']['pullRequest']}}})
    else:
        original = press.pull.gh
        press.pull.gh = lambda args: (json.dumps({**json.loads(original(args)), 'headRefOid': [H1]})
                                      if args[1:3] == ['pr', 'view'] and 'baseRefOid' in args[-1] else original(args))
    if broken != 'worker':
        press.host.finish(dispatch)
    result = press.track(dispatch)
    assert result['state'] == 'worker_completed'
    assert (result['observation'].get('integrity') is not None) is (broken != 'worker')
    refused = press.close(dispatch, code=1, bound=('pr', PR))
    assert 'operation not abandoned' in refused['message'] and press.operation(dispatch)['state'] == 'worker_completed'
    if broken == 'worker':
        press.orca = original
    elif broken == 'reviews':
        press.pull.published = original
    else:
        press.pull.gh = original
    assert told(press.track(dispatch)) == COMMITTED and len(press.posted) == 1
    assert told(press.track(dispatch)) == COMMITTED and len(press.posted) == 1  # settled: history, and no second POST
