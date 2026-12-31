"""An operation that SAWE itself dispatched before 1.4.0 (SEP-0006, E1-c), as this version reads it.

Nothing dispatches any more, and the journals of 1.3.0 have such operations: with what each had to achieve, the contract it was
bound with, and what Orca said it launched. They are shown, tracked, reconciled and counted as the registered ones are.
``before_140.dispatch`` records them as 1.3.0 did (#49 and #55, T7 to T9 and V8 of their acceptance, whose oracles these are). Orca and
GitHub are simulated: no worker is launched and nothing reaches GitHub.
"""
import json

import pytest

import before_140
from acp_fixtures import BASE, H1, PR, REPO
from orca_fixtures import worker, workers_answer
from sawe import coordination
from sawe.journal import Journal
from sawe_dev.context import operation as projected_operation
from sawe_dev.effect_verification import reviews
from sawe_dev.operations import describe, is_followed
from sawe_orca.orca import Orca
from sawe_orca.reconciliation import reconcile_operations
from sawe_orca.runtime import OrcaRuntime
from test_acquisition import hall_profile
from test_managed import MODEL, TARGET, TREE
from test_review_receipt import COMMITTED, Press, told, written

TASK, AGENT = 'task_0000000000aa', 'opencode'
ARCHITECT = {'architectural_review': ('dev.architectural-review', 'architectural-review'),
             'reassessment': ('dev.reassessment', 'architectural-reassessment')}


class Yard(Press):
    """A press whose operations were dispatched by SAWE, and whose Orca also lists its workers."""

    def __init__(self, path, capsys):
        super().__init__(path, capsys)
        self.reshape = lambda receipt: receipt

    def orca(self, args):
        if args[1:3] == ['orchestration', 'worker-list']:
            return workers_answer(args, [worker(d, w['worker']['state'], w['projection']['liveness']['verdict'], w['dispatch']['taskId'])
                                         for d, w in self.host.workers.items()])
        return super().orca(args)

    def dispatched(self, purpose='technical_review', **asked):
        role = 'reviewer' if purpose == 'technical_review' else 'architect'
        (self.path / 'state').mkdir(exist_ok=True)

        def start():
            dispatch = self.host.dispatch(100 + len(self.host.workers), role)
            record = self.host.workers[dispatch]
            record['dispatch']['taskId'] = TASK
            return self.reshape({'dispatchId': dispatch, 'taskId': TASK, 'runId': record['dispatch']['runId'],
                                 'dispatch': {'id': dispatch, 'runId': record['dispatch']['runId'], 'dispatchedAt': record['dispatch']['dispatchedAt']},
                                 'worker': {'startOptions': json.loads(json.dumps(record['worker']['startOptions']))}})
        return before_140.dispatch(self.journal, hall_profile(self), TARGET, purpose, start=start, task=TASK, agent=AGENT, model=MODEL, pr=PR,
                                   snapshot={'head': H1, 'base': BASE}, contract=True,
                                   worktree={'host': 'local', 'id': f'repo::{TREE}', 'directory': TREE}, **asked)['dispatchId']

    def record(self, dispatch):
        return self.journal.by_dispatch(dispatch, 'orca')

    def expected(self, dispatch):
        return json.loads(self.record(dispatch)['expectation'])


@pytest.fixture
def yard(tmp_path, capsys):
    return Yard(tmp_path, capsys)


def test_a_native_reviewer_published_with_1_3_0_is_tracked_until_proven(yard):
    dispatch = yard.dispatched()
    assert yard.publishes(dispatch, written())['receipt']['outcome'] == 'answered' and len(yard.posted) == 1
    assert told(yard.ends(dispatch)) == COMMITTED and len(yard.posted) == 1


@pytest.mark.parametrize('purpose', ARCHITECT)
def test_a_native_architect_is_judged_by_the_contract_of_its_purpose(yard, purpose):
    dispatch = yard.dispatched(purpose)
    contract = yard.expected(dispatch)['contract']
    assert (contract['id'], contract['version']) == (ARCHITECT[purpose][0], 1) and not reviews.unsupported(contract)
    yard.publishes(dispatch, written(ARCHITECT[purpose][1]))
    assert told(yard.ends(dispatch)) == COMMITTED


def test_the_report_of_another_purpose_proves_nothing(yard):
    dispatch = yard.dispatched('reassessment')
    yard.publishes(dispatch, written('architectural-review'))
    assert told(yard.ends(dispatch))[0] != 'committed'


def test_T7_a_native_dispatch_is_not_registered_over(yard):
    dispatch = yard.dispatched()
    out = yard.register(dispatch, 'technical_review', code=1)
    assert 'other values' in out['message'] and 'origin' in out['message']
    assert yard.record(dispatch)['origin'] is None


# T8: what is not told is not recorded as told --------------------------------------------------------------------

@pytest.mark.parametrize('reshape, run', [
    (lambda r: {k: v for k, v in r.items() if k != 'runId'}, 'run_1'),                          # told once
    (lambda r: {**{k: v for k, v in r.items() if k != 'runId'}, 'dispatch': {}}, None),            # told nowhere
    (lambda r: {**r, 'runId': 'run_2'}, None),                                                     # told twice, otherwise
    (lambda r: {**r, 'runId': 7}, None)])
def test_T8_a_run_not_told_or_contradicted_is_none(yard, reshape, run):
    yard.reshape = reshape
    dispatch = yard.dispatched()
    assert yard.expected(dispatch)['execution']['run'] == run


def test_T8_what_was_launched_is_not_presumed_from_what_was_asked(yard):
    yard.reshape = lambda r: {**r, 'worker': {}}
    expected = yard.expected(yard.dispatched())
    assert expected['execution']['runtime'] == {'requested': AGENT, 'launched': None}
    assert expected['execution']['model'] == {'requested': MODEL, 'launched': None}
    yard.reshape = lambda r: r


def test_T8_a_run_that_is_none_proves_nothing(yard):
    yard.reshape = lambda r: {**r, 'runId': 'run_2'}
    dispatch = yard.dispatched()
    yard.publishes(dispatch, written())
    assert told(yard.ends(dispatch))[0] != 'committed'


# T9: one rule for what is followed -----------------------------------------------------------------------------

def test_T9_is_followed():
    assert is_followed({'origin': 'external', 'expectation': None})
    assert is_followed({'origin': None, 'expectation': json.dumps({'purpose': 'correction'})})
    for record in ({'origin': None, 'expectation': None}, {'origin': None, 'expectation': ''},
                   {'origin': None, 'expectation': '{not json'}, {'origin': None, 'expectation': json.dumps({'execution': {}})},
                   {'origin': None, 'expectation': json.dumps({'purpose': ''})}, {'origin': 'other', 'expectation': '{"purpose": "x"}'}):
        assert not is_followed(record), record


def test_T9_a_native_operation_is_described_and_shown_as_followed(yard):
    dispatch = yard.dispatched()
    record = yard.record(dispatch)
    described = yard.next()['operations']
    assert [o['purpose'] for o in described if o['operation_id'] == record['operation_id']] == ['technical_review']
    shown = projected_operation({'id': record['operation_id']}, record, None)
    assert (shown['purpose'], shown['detail']['run']) == ('technical_review', 'run_1')


def test_T9_one_reserved_but_not_started_is_shown_without_its_start(yard):
    preliminary = {'purpose': 'technical_review', 'role': 'reviewer', 'reports': ['technical-review'], 'profiles': ['reviewer'],
                   'effects': ['report_published'], 'findings': [], 'snapshot': {'head': H1, 'base': BASE, 'source': 'observed'},
                   'started_at': None, 'execution': {'run': None, 'task': TASK, 'dispatch': None,
                                                     'runtime': {'requested': AGENT, 'launched': None},
                                                     'model': {'requested': MODEL, 'launched': None}}}
    row = {'origin': None, 'expectation': json.dumps(preliminary), 'observation': None, 'target': TARGET}
    shown = projected_operation({'id': 'op_x'}, row, None)
    assert shown['runtime'] == {'requested': AGENT, 'launched': None, 'observed': None} and shown['detail']['run'] is None


def test_T9_one_without_a_dispatch_is_not_tracked(yard):
    with pytest.raises(before_140.JournalError):
        yard.dispatched(recheck=lambda: ['the worktree is another'])  # reserved, never started
    record, = yard.journal.every()
    assert record['dispatch_id'] is None and is_followed(record)
    with pytest.raises(ValueError, match='no dispatch_id'):
        OrcaRuntime.followed(hall_profile(yard), record)


def test_T9_an_ended_native_operation_has_effects_to_check_and_one_without_a_purpose_failed(yard, tmp_path):
    dispatch = yard.dispatched()
    yard.host.finish(dispatch, 'failed', 'exited')
    orca = Orca(runner=yard.orca)
    found, = [o for o in reconcile_operations(yard.journal, orca) if o['dispatch_id'] == dispatch]
    assert found['reconciled'] == 'worker_completed'
    legacy = Journal(tmp_path / 'legacy.db')
    record, _ = legacy.reserve(operation_key='k', capability='dispatch_developer', target=f'{REPO}#7', executor='orca',
                               expectation={'execution': {'task': 'task_1', 'worktree': 'identity:abc'}})
    attempt = legacy.begin_attempt(record['operation_id'])
    legacy.record_receipt(record['operation_id'], attempt, {'dispatchId': dispatch}, dispatch_id=dispatch)
    found, = reconcile_operations(legacy, orca)
    assert found['reconciled'] == 'failed'


def test_T9_held_counts_a_native_operation(yard):
    dispatch = yard.dispatched()
    record = yard.record(dispatch)
    runtime = OrcaRuntime(**yard.transports(), validator=yard.validate, runtimes={})
    assert runtime._held(hall_profile(yard), [record], ['merge']) != {}
    legacy = {**record, 'expectation': json.dumps({'execution': {'task': TASK, 'worktree': 'identity:abc'}})}
    assert runtime._held(hall_profile(yard), [legacy], ['merge']) == {}
    assert describe(record, [], type('N', (), {'corrections': ()})())['purpose'] == 'technical_review'


@pytest.mark.parametrize('bound', [['not', 'a', 'mapping'], {'value': object()}, {'value': {1, 2}}])
def test_an_expectation_that_cannot_be_recorded_keeps_the_receipt_and_is_uncertain(tmp_path, bound):
    journal = Journal(tmp_path / 'j.db')
    receipt = {'dispatchId': 'ctx_1', 'runId': 'run_1'}
    with pytest.raises(TypeError):
        coordination.submit(journal, key='k', capability='dispatch_reviewer', target=TARGET, parameters={},
                            recheck=lambda: [], start=lambda _: receipt, identify=lambda r: r['dispatchId'],
                            bind_expectation=lambda r, d: bound, executor='orca', expectation={'purpose': 'technical_review'})
    record = journal.by_dispatch('ctx_1', 'orca')
    assert record['state'] == 'uncertain' and record['dispatch_id'] == 'ctx_1'
    assert json.loads(record['receipt']) == receipt and json.loads(record['expectation']) == {'purpose': 'technical_review'}
    assert 'expectation not bound' in record['detail']


# P072-R4: what was launched, where worker-start --full says it -------------------------------

EFFECTIVE = {'agent': 'claude', 'model': 'claude-sonnet-5', 'effort': 'high'}


@pytest.mark.parametrize('receipt, told', [
    ({'runId': 'run_1', 'launch': {'requested': {'agent': 'codex', 'model': 'm'}, 'effective': EFFECTIVE}},
     ('run_1', 'claude', 'claude-sonnet-5', None)),                                                   # at the root, as Orca says it
    ({'runId': 'run_1', 'startOptions': {'launch': {'effective': EFFECTIVE}}}, ('run_1', 'claude', 'claude-sonnet-5', None)),
    ({'runId': 'run_1', 'worker': {'startOptions': {'launch': {'effective': EFFECTIVE}}}}, ('run_1', 'claude', 'claude-sonnet-5', None)),
    ({'runId': 'run_1', 'launch': {'requested': EFFECTIVE}}, ('run_1', None, None, None)),                # asked is not launched
    ({'runId': 'run_1', 'launch': {'requested': EFFECTIVE, 'effective': {}}}, ('run_1', None, None, None)),
    ({'runId': 'run_1', 'startOptions': {'launch': {'effective': EFFECTIVE}}, 'launch': {'effective': EFFECTIVE}},
     ('run_1', 'claude', 'claude-sonnet-5', None)),                                                   # both, and they agree
    ({'runId': 'run_1', 'startOptions': {'launch': {'effective': EFFECTIVE}}, 'launch': {'effective': {**EFFECTIVE, 'model': 'other'}}},
     ('run_1', 'claude', None, None)),                                                                # the model they disagree on
    ({'runId': 'run_1', 'worker': {'startOptions': {'launch': {'effective': EFFECTIVE}}}, 'launch': {'effective': {**EFFECTIVE, 'agent': 'codex'}}},
     ('run_1', None, 'claude-sonnet-5', None)),                                                       # the agent
    ({'runId': 'run_1', 'startOptions': {'launch': {'effective': {'agent': 'claude'}}}, 'launch': {'effective': {'model': 'm'}}},
     ('run_1', 'claude', 'm', None)),                                                                 # each told once
    ({'runId': 'run_1', 'launch': {'effective': {'agent': 7, 'model': ''}}}, ('run_1', None, None, None))])
def test_V8_what_was_launched_is_what_orca_says_it_launched(receipt, told):
    assert before_140.launched(receipt) == told


def test_V8_a_start_that_says_it_at_the_root_is_recorded_as_launched(yard):
    yard.reshape = lambda r: {**r, 'worker': {}, 'launch': {'requested': {'agent': 'codex', 'model': 'm'}, 'effective': EFFECTIVE}}
    expected = yard.expected(yard.dispatched())
    assert expected['execution']['runtime'] == {'requested': AGENT, 'launched': 'claude'}
    assert expected['execution']['model'] == {'requested': MODEL, 'launched': 'claude-sonnet-5'}
