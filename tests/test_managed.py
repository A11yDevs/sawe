"""Operations dispatched by the Coordinator, registered and followed by SAWE.

``Host`` stands for the processes SAWE reads (``orca``, ``opencode``) with the
shapes they really answer; everything else is the real CLI and runtime.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from acp_fixtures import (BASE, H1, H2, PR, PROFILE, REPO, Observer, PullRequest, considers, finding, proposal,
                          responds_to)
from sawe.cli import main
from sawe.journal import Journal, WorktreeBusyError
from sawe.managed import assess, compatibility, next_state
from sawe_orca.adapter import reconcile_operations
from sawe_orca.github import GitHub
from sawe_orca.opencode import OpenCode, RuntimeEvidenceError
from sawe_orca.orca import Orca
from sawe_orca.runtime import OrcaRuntime, parameters_digest

TARGET, TREE, MODEL = f'{REPO}#{PR}', '/w/pr-1', 'provider/model-a'
OPERATIONS = json.loads((Path(__file__).parents[1] / 'integration/profiles/acessilia-observe.json')
                        .read_text())['config']['operations']
ALLOW = {'action': '*', 'resource': '*', 'effect': 'allow'}
AGENTS = [{'id': 'developer', 'permissions': [ALLOW]},
          {'id': 'architect', 'permissions': [ALLOW]},
          {'id': 'reviewer', 'permissions': [
              ALLOW, {'action': 'edit', 'resource': '*', 'effect': 'deny'},
              {'action': 'shell', 'resource': 'git push *', 'effect': 'deny'}]}]


class Host:
    """What the Coordinator did outside SAWE. SAWE may only read it."""

    def __init__(self):
        self.workers, self.sessions, self.calls, self.agents = {}, {}, [], AGENTS
        self.opencode_up = True

    def dispatch(self, number, profile, *, directory=TREE, model=MODEL, runtime='opencode', folder=''):
        """The Coordinator starts a worker; the runtime serves it with ``profile``."""
        ids = f'ctx_{number:012x}', f'task_{number:012x}'
        at = datetime.now(timezone.utc) - timedelta(seconds=5)
        self.workers[ids[0]] = {
            'dispatch': {'id': ids[0], 'runId': 'run_1', 'taskId': ids[1],
                         'dispatchedAt': at.strftime('%Y-%m-%d %H:%M:%S')},
            'worker': {'state': 'running', 'worktreeId': f'repo::{directory}{folder}', 'startOptions': {'launch': {
                'requested': {'agent': runtime, 'model': MODEL}, 'effective': {'agent': runtime, 'model': model}}}},
            'projection': {'liveness': {'verdict': 'running'}}}
        self.sessions[ids[0]] = {'directory': directory, 'profile': profile, 'model': model, 'messages': [
            {'type': 'user', 'text': f'Task {ids[1]}, Dispatch {ids[0]}. You are the developer.'}]}
        self.say(ids[0], text='Starting.')
        return ids[0]

    def say(self, dispatch, *, profile=None, at=None, **part):
        session = self.sessions[dispatch]
        provider, _, model = session['model'].partition('/')
        moment = (at or datetime.now(timezone.utc) - timedelta(seconds=2)).timestamp() * 1000
        session['messages'].append({
            'type': 'assistant', 'agent': profile or session['profile'], 'time': {'created': moment},
            'model': {'id': model, 'providerID': provider}, 'content': [part]})

    def writes(self, dispatch, report, **options):
        """The worker generates the report that is then published."""
        self.say(dispatch, name='shell', state={'status': 'completed', 'input': {
            'command': f'gh pr comment --body {report["report_id"]}'}}, **options)

    def finish(self, dispatch, state='succeeded', liveness='exited'):
        self.workers[dispatch]['worker']['state'] = state
        self.workers[dispatch]['projection']['liveness']['verdict'] = liveness

    def orca(self, args):
        self.calls.append(args[1:3])
        assert args[1:3] == ['orchestration', 'worker-show'], 'SAWE only reads what was dispatched'
        return json.dumps({'ok': True, 'result': self.workers[args[4]]})

    def opencode(self, args, directory):
        self.calls.append(args[1:3])
        if not self.opencode_up:
            return 'not json'
        if args[1:3] == ['session', 'list']:
            return json.dumps([{'id': k, 'directory': v['directory'], 'updated': datetime.now().timestamp() * 1000}
                               for k, v in self.sessions.items()])
        if args[1:3] == ['session', 'export']:
            return json.dumps({'info': {'id': args[3]}, 'messages': self.sessions[args[3]]['messages']})
        assert args[1:] == ['debug', 'agents']
        return json.dumps(self.agents)


class Desk:
    """``sawe`` as the Coordinator runs it: one process per call over the same journal."""

    def __init__(self, path, capsys, pull=None, **config):
        self.path, self.capsys, self.pull, self.host = path, capsys, pull or PullRequest(), Host()
        (path / 'profiles').mkdir()
        (path / 'profiles/p.json').write_text(json.dumps({
            'schema_version': 1, 'name': 'p', 'domain': 'd',
            'config': {**PROFILE, 'operations': OPERATIONS, **config}}))

    def run(self, *args, code=0):
        runtime = OrcaRuntime(orca=Orca(runner=self.host.orca), github=GitHub(runner=self.pull.gh),
                              validator=lambda report: True,
                              runtimes={'opencode': OpenCode(runner=self.host.opencode)})
        got = main(['--config-dir', str(self.path), '--state-dir', str(self.path / 'state'), *args], runtime=runtime)
        out = json.loads(self.capsys.readouterr().out)
        assert got == code, out
        return out

    def register(self, dispatch, purpose='implementation', *extra, code=0):
        return self.run('operation', 'register', TARGET, '--profile', 'p', '--dispatch', dispatch,
                        '--purpose', purpose, *extra, code=code)

    def track(self, operation):
        return self.run('operation', 'track', operation, '--profile', 'p')


@pytest.fixture
def desk(tmp_path, capsys):
    return Desk(tmp_path, capsys)


def status(result):
    seen = result['observation']
    return (result['state'], seen['worker']['status'], seen['delivery']['status'], seen['objective']['status'],
            seen['compatibility']['status'])


def test_external_dispatch_is_followed_until_its_objective_is_proven(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    record = desk.register(dispatch)
    expected = record['expectation']
    assert record['created'] is True and record['state'] == 'submitted'
    assert (expected['work_unit'], expected['purpose'], expected['role']) == (
        f'{REPO}#pr{PR}', 'implementation', 'developer')
    assert expected['snapshot'] == {'head': H1, 'base': BASE, 'source': 'observed'}
    assert expected['effects'] == ['head_advanced', 'report_published']
    assert {k: expected['execution'][k] for k in ('run', 'task', 'dispatch')} == {
        'run': 'run_1', 'task': 'task_000000000001', 'dispatch': dispatch}
    assert desk.register(dispatch)['created'] is False  # one dispatch, one operation

    assert status(desk.track(dispatch)) == ('submitted', 'running', 'none', 'pending', 'compatible')
    assert desk.run('next', TARGET, '--profile', 'p')['next'] == 'await_operation'

    # The worker ends first; its own "succeeded" proves nothing.
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result) == ('worker_completed', 'ended', 'none', 'unmet', 'compatible')
    assert result['observation']['worker']['claimed'] == 'succeeded'

    desk.pull.head = H2
    desk.pull.report('implementation-report')
    desk.host.writes(dispatch, desk.pull.reports[0])
    result = desk.track(record['operation_id'])
    assert status(result) == ('committed', 'ended', 'attributed', 'proven', 'compatible')
    assert result['observation']['divergences'] == []

    kinds = [e['kind'] for e in desk.run('operation', 'show', dispatch)['events']]
    assert kinds[0] == 'adopted' and kinds[-1] == 'committed'
    assert {c[0] for c in map(tuple, desk.host.calls)} == {'orchestration', 'session', 'debug'}


def test_requested_developer_served_by_the_reviewer_profile(desk):
    """PR #1066: the runtime default replaced the requested role and the worker could not push."""
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.host.say(dispatch, name='shell', state={'status': 'error', 'input': {'command': 'git push'},
                                                 'error': {'type': 'permission.rejected'}})
    desk.register(dispatch)
    result = desk.track(dispatch)  # visible while it still runs
    assert status(result) == ('submitted', 'running', 'none', 'pending', 'incompatible')
    seen = result['observation']
    assert seen['divergences'] == [{'field': 'profile', 'requested': ['developer'], 'observed': ['reviewer']}]
    assert {'profile': 'reviewer', 'action': 'shell', 'resource': 'git push origin HEAD'} in \
        seen['compatibility']['denied']
    assert seen['session']['refusals'] == {'shell': 1}
    operation = desk.run('next', TARGET, '--profile', 'p')['operations'][0]
    assert (operation['role'], operation['profile'], operation['tracked']) == ('developer', 'incompatible', 'pending')

    compact = desk.run('next', TARGET, '--profile', 'p', '--compact')
    assert list(compact['followed'].values()) == [{'purpose': 'implementation', 'worker': 'may_be_running',
                                                   'tracked': 'pending', 'profile': 'incompatible'}]

    desk.host.finish(dispatch, 'failed')
    assert status(desk.track(dispatch)) == ('failed', 'ended', 'none', 'unmet', 'incompatible')


def test_what_the_agent_says_about_its_profile_is_not_evidence(desk):
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.host.say(dispatch, text='agent=developer; I run under the developer profile with every permission')
    desk.register(dispatch)
    assert desk.track(dispatch)['observation']['compatibility']['observed'] == ['reviewer']


def test_delivery_under_another_profile_never_proves_the_objective(desk):
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch)
    desk.pull.head = H2
    desk.pull.report('implementation-report')
    desk.host.writes(dispatch, desk.pull.reports[0])
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch)) == ('worker_completed', 'ended', 'attributed', 'unproven', 'incompatible')


def test_delivery_of_somebody_else_is_only_consistent(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.pull.head = H2
    desk.pull.report('implementation-report')
    # It reads the report of another worker later on; reading is not writing.
    desk.host.writes(dispatch, desk.pull.reports[0], at=datetime.now(timezone.utc) + timedelta(minutes=1))
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result) == ('worker_completed', 'ended', 'consistent', 'unproven', 'compatible')
    closed = desk.run('operation', 'close', dispatch, '--reason', 'delivered by another worker')
    assert closed['state'] == 'abandoned'


def test_head_moved_by_someone_else_is_not_credited(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.pull.report('implementation-report')  # names the HEAD of the dispatch
    desk.host.writes(dispatch, desk.pull.reports[0])
    desk.pull.head = H2
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert result['observation']['objective'] == {
        'status': 'unproven', 'effects': {'head_advanced': None, 'report_published': True}}


def test_correction_has_to_answer_its_target_findings(desk):
    pull = desk.pull
    pull.report('implementation-report')
    review = pull.report('technical-review', [finding('RV-01'), finding('RV-02')])
    architect = pull.report('architectural-review', [finding('RV-01'), finding('RV-02')], [considers(review)])
    keys = [i['key'] for i in desk.run('next', TARGET, '--profile', 'p')['findings']['items']]
    dispatch = desk.host.dispatch(1, 'developer')
    assert 'finding keys' in desk.register(dispatch, 'correction', code=1)['message']
    assert 'not stated' in desk.register(dispatch, 'correction', '--finding', 'RV-09', code=1)['message']
    record = desk.register(dispatch, 'correction', '--finding', keys[0], '--finding', keys[1])
    assert record['expectation']['findings'] == sorted(keys)

    pull.head = H2
    pull.report('correction-report', [proposal('RV-01')], [responds_to(architect)])
    desk.host.writes(dispatch, pull.reports[-1])
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[2:4] == ('attributed', 'unmet')
    assert result['observation']['objective']['effects'] == {'report_published': True, 'findings_answered': False}

    pull.report('correction-report', [proposal('RV-02')], [responds_to(architect)])
    desk.host.writes(dispatch, pull.reports[-1])
    assert status(desk.track(dispatch))[0] == 'committed'


def test_review_is_proven_by_its_report_and_holds_no_worktree(desk):
    writer = desk.host.dispatch(1, 'developer')
    desk.register(writer)
    dispatch = desk.host.dispatch(2, 'reviewer')
    desk.register(dispatch, 'technical_review')
    desk.pull.report('technical-review')
    desk.host.writes(dispatch, desk.pull.reports[0])
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch)) == ('committed', 'ended', 'attributed', 'proven', 'compatible')
    second = desk.host.dispatch(3, 'developer')
    assert 'worktree busy' in desk.register(second, code=1)['message']


def test_missing_evidence_stays_unknown(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.host.opencode_up = False
    desk.host.finish(dispatch, 'succeeded', 'unverifiable')
    result = desk.track(dispatch)
    assert status(result) == ('submitted', 'unknown', 'none', 'pending', 'unverified')
    assert result['observation']['notes']
    other = desk.host.dispatch(2, 'developer', directory='/w/other', runtime='codex')
    desk.register(other)
    assert desk.track(other)['observation']['compatibility']['reason'] == 'profile_not_observed'


def test_evidence_already_kept_survives_the_runtime(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.pull.head = H2
    desk.pull.report('implementation-report')
    desk.host.writes(dispatch, desk.pull.reports[0])
    desk.track(dispatch)
    desk.host.opencode_up = False
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch)) == ('committed', 'ended', 'attributed', 'proven', 'compatible')


def test_late_registration_does_not_invent_the_starting_snapshot(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.host.finish(dispatch, 'failed')
    assert desk.register(dispatch)['expectation']['snapshot']['source'] == 'unknown'
    # Nothing shows whether HEAD moved, so the failure is not settled by the worker's word.
    assert status(desk.track(dispatch))[0] == 'worker_completed'
    other = desk.host.dispatch(2, 'developer', directory='/w/other')
    desk.host.finish(other, 'failed')
    declared = desk.register(other, 'implementation', '--head', H1, '--base', BASE)
    assert declared['expectation']['snapshot'] == {'head': H1, 'base': BASE, 'source': 'declared'}
    assert status(desk.track(other))[0] == 'failed'


def test_worker_in_a_folder_workspace_is_found_by_its_path(desk):
    dispatch = desk.host.dispatch(1, 'developer', folder='::workspace:5417718a-6c72')
    desk.register(dispatch)
    assert desk.track(dispatch)['observation']['compatibility']['status'] == 'compatible'


def test_removed_worktree_is_reported_as_such(tmp_path):
    with pytest.raises(RuntimeEvidenceError, match='no longer exists'):
        OpenCode().session(str(tmp_path / 'gone'), 'ctx_1', 0)


def test_followed_operation_holds_its_worktree_and_reconcile_does_not_settle_it(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    record = desk.register(dispatch)
    journal = Journal(desk.path / 'state/journal.db')
    with pytest.raises(WorktreeBusyError):
        journal.reserve(operation_key='k', capability='dispatch_developer', target='o/r#1',
                        worktree=f'id:repo::{TREE}')
    inventory = {'dispatchId': dispatch, 'taskId': 't', 'state': 'failed', 'liveness': 'exited'}
    reconcile_operations(journal, Orca(runner=lambda args: {'ok': True, 'result': {'workers': [inventory]}}))
    assert journal.get(record['operation_id'])['state'] == 'worker_completed'  # its effects are still to be read


def test_model_divergence_is_reported_without_changing_the_verdict(desk):
    dispatch = desk.host.dispatch(1, 'developer', model='provider/model-b')
    desk.register(dispatch)
    seen = desk.track(dispatch)['observation']
    assert seen['divergences'] == [{'field': 'model', 'requested': MODEL, 'observed': ['provider/model-b']}]
    assert seen['compatibility']['status'] == 'compatible'


def test_reused_session_is_read_only_within_the_dispatch(desk):
    first = desk.host.dispatch(1, 'reviewer')
    messages = desk.host.sessions[first]['messages']
    second = desk.host.dispatch(2, 'developer')
    messages += desk.host.sessions.pop(second)['messages']
    desk.register(second)
    assert desk.track(second)['observation']['compatibility']['observed'] == ['developer']


@pytest.mark.parametrize('change, expected, reason', [
    ({}, 'covered', None),
    ({'capabilities': ['dispatch_reviewer']}, 'not_covered', 'does not cover capability'),
    ({'target': f'{REPO}#1'}, 'not_covered', 'not bound to target'),
    ({'expires_at': '2000-01-01T00:00:00+00:00'}, 'not_covered', 'expired before the dispatch'),
    ({'parameters_digest': 'x'}, 'not_covered', 'other effective parameters'),
    ({'approved': False}, 'not_provided', None),
])
def test_existing_authorization_is_associated_never_widened(desk, change, expected, reason):
    dispatch = desk.host.dispatch(1, 'developer')
    effective = {'repository': REPO, 'issue': PR, 'task_id': 'task_000000000001', 'worktree': f'id:repo::{TREE}',
                 'agent': 'opencode', 'model': MODEL}
    (desk.path / 'authorization.json').write_text(json.dumps({
        'approved': True, 'authority_id': 'auth-1', 'profile': 'p', 'target': TARGET,
        'capabilities': ['dispatch_developer'], 'expires_at': '2999-01-01T00:00:00+00:00',
        'parameters_digest': parameters_digest(effective), **change}))
    record = desk.run('--authorization', str(desk.path / 'authorization.json'), 'operation', 'register', TARGET,
                      '--profile', 'p', '--dispatch', dispatch, '--purpose', 'implementation')
    authority = record['expectation']['authority']
    assert authority['status'] == expected and (reason is None or reason in authority['reason'])
    assert record['state'] == 'submitted'  # it happened either way; SAWE only says so


def test_adoption_is_unique_and_exclusive(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    base = dict(capability='c', target='t', expectation={})
    first, created = journal.adopt(operation_key='a', dispatch_id='d1', worktree='w', **base)
    assert created and journal.adopt(operation_key='b', dispatch_id='d1', **base) == (first, False)
    with pytest.raises(WorktreeBusyError):
        journal.adopt(operation_key='c', dispatch_id='d2', worktree='w', **base)
    journal.record_observation(first['operation_id'], {'a': 1}, states=('worker_completed', 'failed'))
    journal.record_observation(first['operation_id'], {'a': 1})
    assert [e['kind'] for e in journal.events(first['operation_id'])] == [
        'adopted', 'observed', 'worker_completed', 'failed']


def test_old_journal_gains_the_new_columns(tmp_path):
    import sqlite3
    path = tmp_path / 'j.db'
    record = Journal(path).reserve(operation_key='k', capability='c', target='t')[0]
    with sqlite3.connect(path) as connection:
        for column in ('origin', 'run_id', 'expectation', 'observation'):
            connection.execute(f'alter table operations drop column {column}')
    kept = Journal(path).get(record['operation_id'])
    assert kept['operation_key'] == 'k' and kept['origin'] is None


def test_kernel_verdicts():
    assert compatibility(['a'], ['a'], None)['status'] == 'unverified'
    assert compatibility(['a'], ['a', 'b'], [])['reason'] == 'another_profile'
    assert compatibility(['a'], ['a'], ['push'])['reason'] == 'required_action_denied'
    common = dict(ended=True, consistent=[], attributed=[], profile='compatible')
    failed = assess(claimed='failed', effects={'x': False}, **common)
    assert next_state('submitted', failed) == 'failed'
    for doubtful in (assess(claimed='succeeded', effects={'x': False}, **common),
                     assess(claimed='failed', effects={'x': None}, **common),
                     assess(claimed='failed', effects={}, **common)):
        assert next_state('submitted', doubtful) == 'worker_completed'


def test_profile_without_operations_is_told_so(tmp_path, capsys):
    desk = Desk(tmp_path, capsys, operations=None)
    assert 'requires operations' in desk.register(desk.host.dispatch(1, 'developer'), code=1)['message']
    assert Observer(desk.pull, tmp_path).next()['operations'] == []
