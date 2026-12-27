import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pytest

from sawe.work_unit import ResourceRef
from sawe import Action
from sawe.journal import CapacityError, Journal, JournalError
from orca_fixtures import listing, shown, workers_answer
from sawe.layout import default_config_root, default_state_root
from sawe.profile import ProjectProfile
from sawe_dev.published import COMMENT
from sawe_orca.adapter import OrcaDomain, operation_key, reconcile_operations
from sawe_orca.github import GitHub, GitHubError
from sawe_orca.orca import Orca, OrcaError
from sawe_orca.runtime import OrcaRuntime


def cfg(**overrides):
    base = dict(repository="demo/repo", issue=1, task_id="task_abc", worktree="identity:abc",
                agent="codex", model="model-a", approved=True,
                expires_at=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
                single_launch_within_global_limit=True, model_and_account_verified=True,
                dependencies_and_exclusive_worktree_verified=True)
    base.update(overrides)
    return base


def orca_runner(workers=None, fail_start=False, calls=None):
    def run(args):
        if 'worker-start' in args:
            if calls is not None:
                calls.append(args)
            if fail_start:
                raise subprocess.TimeoutExpired('orca', 1)
            return {'ok': True, 'result': {'dispatchId': 'd1', 'taskId': 'task_abc'}}
        if 'worktree' in args:
            return shown(args)
        if 'worker-list' in args:
            return workers_answer(args, workers or [])
        return {'ok': True, 'result': {}}
    return run


def github_runner(_):
    return {'state': 'OPEN'}


# --- Inventário inválido -------------------------------------------------

def test_invalid_inventory_is_rejected():
    orca = Orca(runner=listing([{'dispatchId': 'x'}]))
    with pytest.raises(OrcaError, match='invalid worker inventory'):
        orca.inventory()


def test_invalid_inventory_blocks_capacity(tmp_path):
    orca = Orca(runner=listing([{'state': 'working'}]))
    domain = OrcaDomain(cfg(), Journal(tmp_path / 'j.db'), orca, GitHub(runner=github_runner))
    facts = domain.observe(Action('dispatch_developer', 'demo/repo#1'))
    assert facts['orca_available'] is False
    assert facts['capacity_available'] is False


# --- Autorização cruzada -------------------------------------------------

def test_cross_authorization_is_rejected(tmp_path):
    runtime = OrcaRuntime(orca=Orca(runner=orca_runner()), github=GitHub(runner=github_runner))
    profile = ProjectProfile(name='alpha', file=tmp_path / 'p.json', domain='demo',
                             config={'repository': 'demo/repo', 'issue': 1})
    authorization = {'profile': 'beta', 'approved': True,
                     'expires_at': (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}
    with pytest.raises(ValueError, match='not bound to profile'):
        runtime.capability('orca', 'dispatch_developer', {}, profile=profile,
                           authorization=authorization, parameters={},
                           journal=Journal(tmp_path / 'j.db'))


def test_parameters_digest_binding(tmp_path):
    from sawe.authorization import parameters_digest
    runtime = OrcaRuntime(orca=Orca(runner=orca_runner()), github=GitHub(runner=github_runner))
    profile = ProjectProfile(name='alpha', file=tmp_path / 'p.json', domain='demo',
                             config={'repository': 'demo/repo', 'issue': 1})
    authorization = {'profile': 'alpha', 'target': 'demo/repo#1', 'capabilities': ['dispatch_developer'],
                     'parameters_digest': parameters_digest({'repository': 'demo/repo', 'issue': 2}),
                     'approved': True,
                     'expires_at': (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}
    with pytest.raises(ValueError, match='effective parameters'):
        runtime.capability('orca', 'dispatch_developer', {}, profile=profile,
                           authorization=authorization, parameters={},
                           journal=Journal(tmp_path / 'j.db'))


# --- Identidade semântica x tentativas -----------------------------------

def test_operation_key_ignores_execution_attributes():
    base = {'issue': 1, 'repository': 'demo/repo'}
    first = operation_key(cfg(model='model-a', agent='codex'), 'dispatch_developer',
                          {**base, 'model': 'model-a', 'agent': 'codex', 'task_id': 'task_a', 'worktree': 'identity:a'})
    second = operation_key(cfg(model='model-b', agent='pi'), 'dispatch_developer',
                           {**base, 'model': 'model-b', 'agent': 'pi', 'task_id': 'task_b', 'worktree': 'identity:b'})
    assert first == second
    other_head = operation_key(cfg(), 'dispatch_developer', {**base, 'head_sha': 'abc'})
    assert other_head != first


def test_attempts_are_separate_from_operation(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    record = journal.reserve(operation_key='k', capability='c', target='t')[0]
    operation = record['operation_id']
    first = journal.begin_attempt(operation)
    with pytest.raises(JournalError, match='reconcile before'):
        journal.begin_attempt(operation)          # active attempt
    journal.record_failure(operation, first, 'timeout')
    with pytest.raises(JournalError, match='reconcile the previous'):
        journal.begin_attempt(operation)          # uncertain attempt is fenced
    journal.mark(operation, 'not_committed', detail='proven not executed')
    journal.reopen(operation, 'proven not executed')
    second = journal.begin_attempt(operation)     # new attempt, same operation
    assert first != second
    rows = journal.attempts(operation)
    assert [r['number'] for r in rows] == [1, 2]
    assert rows[0]['state'] == 'not_committed'
    assert journal.get(operation)['attempt'] == 2


def test_invalid_transition_is_rejected(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    record, _ = journal.reserve(operation_key='k', capability='c', target='t')
    with pytest.raises(JournalError, match='invalid transition'):
        journal.mark(record['operation_id'], 'committed')


# --- Concorrência entre operações distintas ------------------------------

def test_capacity_is_atomic_between_distinct_operations(tmp_path):
    barrier = Barrier(2)

    def attempt(issue):
        journal = Journal(tmp_path / 'j.db')
        domain = OrcaDomain(cfg(issue=issue), journal, Orca(runner=orca_runner()), GitHub(runner=github_runner),
                            worker_limit=1)
        barrier.wait(timeout=5)
        try:
            domain.execute(Action('dispatch_developer', f'demo/repo#{issue}'))
            return 'submitted'
        except CapacityError:
            return 'capacity'

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, (1, 2)))
    assert sorted(results) == ['capacity', 'submitted']


def test_worktree_is_exclusive(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    orca, github = Orca(runner=orca_runner()), GitHub(runner=github_runner)
    first = OrcaDomain(cfg(issue=1), journal, orca, github)
    second = OrcaDomain(cfg(issue=2), journal, orca, github)
    first.execute(Action('dispatch_developer', 'demo/repo#1'))
    with pytest.raises(JournalError, match='resource busy'):
        second.execute(Action('dispatch_developer', 'demo/repo#2'))


# --- Reconciliação ambígua e recuperação ---------------------------------

def test_ambiguous_reconciliation_does_not_pick(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    domain = OrcaDomain(cfg(), journal, Orca(runner=orca_runner()), GitHub(runner=github_runner))
    domain.execute(Action('dispatch_developer', 'demo/repo#1'))
    another = {'dispatchId': 'd2', 'taskId': 't2', 'state': 'failed', 'liveness': 'exited'}
    observations = reconcile_operations(journal, Orca(runner=lambda args: {'ok': True, 'result': another}))
    assert observations[0]['orca'] == 'unavailable' and 'another dispatch' in observations[0]['detail']
    assert 'reconciled' not in observations[0]
    assert journal.get(observations[0]['operation_id'])['state'] == 'submitted'


def test_recovery_after_interruption(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    domain = OrcaDomain(cfg(), journal, Orca(runner=orca_runner()), GitHub(runner=github_runner))
    domain.execute(Action('dispatch_developer', 'demo/repo#1'))
    record = journal.pending()[0]
    # The process is interrupted after the receipt: the operation stays fenced.
    journal.mark(record['operation_id'], 'uncertain', detail='interrupted before result')
    reopened = Journal(tmp_path / 'j.db')
    assert reopened.pending()[0]['state'] == 'uncertain'
    workers = [{'dispatchId': 'd1', 'taskId': 'task_abc', 'state': 'succeeded', 'liveness': 'exited'}]
    observations = reconcile_operations(reopened, Orca(runner=listing(workers)))
    assert observations[0]['reconciled'] == 'worker_completed'


def test_uncertain_without_receipt_is_not_matched(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    domain = OrcaDomain(cfg(), journal, Orca(runner=orca_runner(fail_start=True)), GitHub(runner=github_runner))
    with pytest.raises(subprocess.TimeoutExpired):
        domain.execute(Action('dispatch_developer', 'demo/repo#1'))
    workers = [{'dispatchId': 'd1', 'taskId': 'task_abc', 'state': 'succeeded', 'liveness': 'exited'}]
    observations = reconcile_operations(journal, Orca(runner=listing(workers)))
    # No exact dispatch identity was observed: nothing is selected.
    assert observations[0]['orca'] == 'not_found'
    assert journal.pending()[0]['state'] == 'uncertain'


# --- Migração do journal antigo -----------------------------------------

# --- XDG ----------------------------------------------------------------

def test_xdg_directories(monkeypatch, tmp_path):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'config'))
    monkeypatch.setenv('XDG_STATE_HOME', str(tmp_path / 'state'))
    assert default_config_root() == tmp_path / 'config/sawe'
    assert default_state_root() == tmp_path / 'state/sawe'


# --- P1-01/02/03: contabilidade de capacidade ----------------------------

def recorded_dispatch(journal, issue, dispatch):
    record, _ = journal.reserve(operation_key=f'k{issue}', capability='dispatch_developer',
                                target=f'demo/repo#{issue}', resource=ResourceRef('n', 'k', str(issue)))
    attempt = journal.begin_attempt(record['operation_id'])
    journal.record_receipt(record['operation_id'], attempt,
                           {'dispatchId': dispatch, 'taskId': 't'}, dispatch_id=dispatch)
    return record


def test_capacity_counts_the_union_of_orca_and_journal(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    for i in range(1, 5):
        recorded_dispatch(journal, i, f'd{i}')
    record, created = journal.reserve(
        operation_key='k5', capability='c', target='demo/repo#5', resource=ResourceRef('n', 'k', '5'),
        capacity_limit=8, observed_dispatch_ids=('d1', 'd2', 'd3', 'd4'))
    assert created  # 4 occupied, not 8


def test_uncertain_operation_keeps_its_slot(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    blocked = OrcaDomain(cfg(issue=1, worktree='identity:a'), journal,
                         Orca(runner=orca_runner(fail_start=True)), GitHub(runner=github_runner), worker_limit=1)
    with pytest.raises(subprocess.TimeoutExpired):
        blocked.execute(Action('dispatch_developer', 'demo/repo#1'))
    other = OrcaDomain(cfg(issue=2, worktree='identity:b'), journal,
                       Orca(runner=orca_runner()), GitHub(runner=github_runner), worker_limit=1)
    with pytest.raises(CapacityError):
        other.execute(Action('dispatch_developer', 'demo/repo#2'))


def test_worker_completed_releases_the_slot(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    first = OrcaDomain(cfg(issue=1, worktree='identity:a'), journal,
                       Orca(runner=orca_runner()), GitHub(runner=github_runner), worker_limit=1)
    first.execute(Action('dispatch_developer', 'demo/repo#1'))
    workers = [{'dispatchId': 'd1', 'taskId': 'task_abc', 'state': 'succeeded', 'liveness': 'exited'}]
    reconcile_operations(journal, Orca(runner=listing(workers)))
    second = OrcaDomain(cfg(issue=2, worktree='identity:b'), journal,
                        Orca(runner=orca_runner()), GitHub(runner=github_runner), worker_limit=1)
    assert second.execute(Action('dispatch_developer', 'demo/repo#2'))['dispatchId'] == 'd1'


# --- P1-05: override não escapa da autorização ---------------------------

def test_override_cannot_escape_authorization(tmp_path):
    runtime = OrcaRuntime(orca=Orca(runner=orca_runner()), github=GitHub(runner=github_runner))
    profile = ProjectProfile(name='alpha', file=tmp_path / 'p.json', domain='demo',
                             config={'repository': 'demo/repo', 'issue': 10})
    authorization = {'profile': 'alpha', 'target': 'demo/repo#10', 'capabilities': ['dispatch_developer'],
                     'approved': True,
                     'expires_at': (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}
    with pytest.raises(ValueError, match='target'):
        runtime.capability('orca', 'dispatch_developer', {}, profile=profile,
                           authorization=authorization, parameters={'issue': 20},
                           journal=Journal(tmp_path / 'j.db'))


# --- P1-07: incerteza legada bloqueia o alvo -----------------------------

# --- P2-04: registro explícito de capacidades ----------------------------

def test_unknown_capability_is_rejected(tmp_path):
    runtime = OrcaRuntime(orca=Orca(runner=orca_runner()), github=GitHub(runner=github_runner))
    profile = ProjectProfile(name='alpha', file=tmp_path / 'p.json', domain='demo',
                             config={'repository': 'demo/repo', 'issue': 1})
    authorization = {'profile': 'alpha', 'target': 'demo/repo#1', 'capabilities': ['dispatch_developer'],
                     'approved': True,
                     'expires_at': (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}
    with pytest.raises(ValueError, match='unsupported capability'):
        runtime.capability('orca', 'dispatch_reviewer', {}, profile=profile,
                           authorization=authorization, parameters={}, journal=Journal(tmp_path / 'j.db'))


# --- P2-06: saída do doctor ----------------------------------------------

def test_doctor_returns_nonzero_on_failure(tmp_path, capsys):
    from sawe.cli import main

    class Runtime:
        domain, capabilities = 'd', ()

        def doctor(self, layout):
            return [{'check': 'failing', 'ok': False}]

    assert main(['--config-dir', str(tmp_path), 'doctor'], runtimes=[Runtime()]) == 1


def test_receipt_persistence_is_atomic(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    record, _ = journal.reserve(operation_key='k', capability='c', target='t', resource=ResourceRef('n', 'k', 'a'))
    attempt = journal.begin_attempt(record['operation_id'])
    with pytest.raises(JournalError):
        journal.record_receipt(record['operation_id'], 'at_unknown', {'dispatchId': 'd1'}, dispatch_id='d1')
    # Nothing was half-written: operation and attempt keep their prior state.
    assert journal.get(record['operation_id'])['state'] == 'intended'
    assert journal.attempts(record['operation_id'])[0]['state'] == 'started'
    journal.record_receipt(record['operation_id'], attempt, {'dispatchId': 'd1'}, dispatch_id='d1')
    assert journal.get(record['operation_id'])['dispatch_id'] == 'd1'


# --- P1-09/10/11/12/13, P2-07/08/10 --------------------------------------

def test_historical_workers_do_not_occupy_capacity(tmp_path):
    history = [{'dispatchId': f'h{i}', 'taskId': 't', 'state': 'succeeded', 'liveness': 'exited'}
               for i in range(100)]
    domain = OrcaDomain(cfg(), Journal(tmp_path / 'j.db'), Orca(runner=orca_runner(workers=history)),
                        GitHub(runner=github_runner))
    assert domain.observe(Action('dispatch_developer', 'demo/repo#1'))['capacity_available']
    assert domain.execute(Action('dispatch_developer', 'demo/repo#1'))['dispatchId'] == 'd1'


@pytest.mark.parametrize('liveness,expected', [('running', 'submitted'), ('exited', 'worker_completed')])
def test_reconcile_requires_exited_worker(tmp_path, liveness, expected):
    journal = Journal(tmp_path / 'j.db')
    domain = OrcaDomain(cfg(), journal, Orca(runner=orca_runner()), GitHub(runner=github_runner))
    domain.execute(Action('dispatch_developer', 'demo/repo#1'))
    workers = [{'dispatchId': 'd1', 'taskId': 'task_abc', 'state': 'succeeded', 'liveness': liveness}]
    reconcile_operations(journal, Orca(runner=listing(workers)))
    assert journal.pending()[0]['state'] == expected


def test_executor_blocks_even_if_policy_allows(tmp_path):
    from sawe import Capability, Engine
    from sawe.engine import Decision

    class Permissive:
        def evaluate(self, action, facts):
            return Decision(True, ())

    journal = Journal(tmp_path / 'j.db')
    domain = OrcaDomain(cfg(approved=False), journal, Orca(runner=orca_runner()), GitHub(runner=github_runner))
    engine = Engine(Permissive(), {'dispatch_developer': Capability(domain.observe, domain.execute)})
    with pytest.raises(JournalError, match='not approved'):
        engine.run(Action('dispatch_developer', 'demo/repo#1'), execute=True)
    assert journal.summary() == {'not_committed': 1}


def test_digest_covers_effective_profile_values(tmp_path):
    from sawe.authorization import parameters_digest
    runtime = OrcaRuntime(orca=Orca(runner=orca_runner()), github=GitHub(runner=github_runner))
    authorization = {'profile': 'alpha', 'target': 'demo/repo#10', 'capabilities': ['dispatch_developer'],
                     'parameters_digest': parameters_digest({'repository': 'demo/repo', 'issue': 10}),
                     'approved': True,
                     'expires_at': (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}
    profile = ProjectProfile(name='alpha', file=tmp_path / 'p.json', domain='demo',
                             config={'repository': 'demo/repo', 'issue': 10})
    runtime._authorize('dispatch_developer', profile, authorization, runtime._effective(profile, {}))
    changed = ProjectProfile(name='alpha', file=tmp_path / 'p.json', domain='demo',
                             config={'repository': 'demo/repo', 'issue': 11})
    with pytest.raises(ValueError, match='target'):
        runtime._authorize('dispatch_developer', changed, authorization, runtime._effective(changed, {}))
    same_target = ProjectProfile(name='alpha', file=tmp_path / 'p.json', domain='demo',
                                 config={'repository': 'demo/repo', 'issue': 10, 'agent': 'other'})
    with pytest.raises(ValueError, match='effective parameters'):
        runtime._authorize('dispatch_developer', same_target, authorization, runtime._effective(same_target, {}))


def test_authority_renewal_keeps_identity():
    first = operation_key(cfg(authority_id='authority-1'), 'dispatch_developer', {})
    second = operation_key(cfg(authority_id='authority-2'), 'dispatch_developer', {})
    assert first == second


def test_transaction_rolls_back_between_updates(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    record = journal.reserve(operation_key='k', capability='c', target='t')[0]
    operation = record['operation_id']
    attempt = journal.begin_attempt(operation)
    journal.mark(operation, 'uncertain', detail='fenced')
    with pytest.raises(JournalError):
        journal.record_receipt(operation, attempt, {'dispatchId': 'd1'}, dispatch_id='d1')
    # The attempt update ran first and was rolled back with the invalid operation transition.
    assert journal.attempts(operation)[0]['state'] == 'started'
    assert journal.get(operation)['state'] == 'uncertain'


# --- P1-15/16/17/18 ------------------------------------------------------

def test_terminal_state_with_running_liveness_is_active():
    workers = [{'dispatchId': 'd1', 'taskId': 't', 'state': 'succeeded', 'liveness': 'running'}]
    assert Orca(runner=listing(workers)).inventory().active == workers
    exited = [{'dispatchId': 'd2', 'taskId': 't', 'state': 'failed', 'liveness': 'exited'}]
    assert Orca(runner=listing(exited)).inventory().active == []


def test_failed_worker_not_exited_keeps_resources(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    recorded_dispatch(journal, 1, 'd1')
    workers = [{'dispatchId': 'd1', 'taskId': 't', 'state': 'failed', 'liveness': 'running'}]
    reconcile_operations(journal, Orca(runner=listing(workers)))
    assert journal.pending()[0]['state'] == 'submitted'


def test_reconcile_legacy_worker_completed(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    record = journal.reserve(operation_key='k', capability='c', target='t')[0]
    operation = record['operation_id']
    attempt = journal.begin_attempt(operation)
    journal.record_receipt(operation, attempt, {'dispatchId': 'd9'}, dispatch_id='d9')
    journal.mark(operation, 'worker_completed', detail='legacy')
    workers = [{'dispatchId': 'd9', 'taskId': 't', 'state': 'succeeded', 'liveness': 'exited'}]
    observations = reconcile_operations(journal, Orca(runner=listing(workers)))
    assert journal.get(operation)['state'] == 'worker_completed'
    assert observations[0]['dispatch_id'] == 'd9'


def test_no_attempt_after_submitted(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    record = journal.reserve(operation_key='k', capability='c', target='t')[0]
    attempt = journal.begin_attempt(record['operation_id'])
    journal.record_receipt(record['operation_id'], attempt, {'dispatchId': 'd1'}, dispatch_id='d1')
    with pytest.raises(JournalError, match='reconcile the previous dispatch'):
        journal.begin_attempt(record['operation_id'])


# --- the host and the kernel ----------------------------------------------

def test_reconcile_leaves_the_operations_of_another_executor(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    journal.adopt(operation_key='k', capability='c', target='t', dispatch_id='d1', expectation={}, executor='local')
    workers = [{'dispatchId': 'd1', 'taskId': 't', 'state': 'succeeded', 'liveness': 'exited'}]
    assert reconcile_operations(journal, Orca(runner=listing(workers))) == []
    assert journal.pending()[0]['state'] == 'submitted'


def test_a_profile_never_attests_even_if_it_was_not_loaded_from_a_file(tmp_path):
    runtime = OrcaRuntime(orca=Orca(runner=orca_runner()), github=GitHub(runner=github_runner))
    profile = ProjectProfile(name='alpha', file=tmp_path / 'p.json', domain='demo',
                             config={'model_and_account_verified': True})
    with pytest.raises(ValueError, match='must not attest'):
        runtime.capability('orca', 'dispatch_developer', {}, profile=profile, authorization={}, parameters={},
                           journal=Journal(tmp_path / 'j.db'))


def test_capabilities_are_registered_by_the_host(tmp_path):
    made = []
    runtime = OrcaRuntime(orca=Orca(runner=orca_runner()), github=GitHub(runner=github_runner),
                          capabilities={('local', 'notify'): lambda name, *_: made.append(name)})
    profile = ProjectProfile(name='alpha', file=tmp_path / 'p.json', domain='demo', config={})
    common = dict(profile=profile, authorization={}, parameters={}, journal=Journal(tmp_path / 'j.db'))
    runtime.capability('local', 'notify', {}, **common)
    assert made == ['notify']
    with pytest.raises(ValueError, match='unsupported adapter'):
        runtime.capability('orca', 'notify', {}, **common)


def gh_fails(monkeypatch, stderr, stdout='', code=1):
    monkeypatch.setattr(subprocess, 'run', lambda args, **_: subprocess.CompletedProcess(args, code, stdout, stderr))


@pytest.mark.parametrize('told, secret', [
    ('> Authorization: Bearer SYNTHETICMARKER', 'SYNTHETICMARKER'),
    ("fatal: unable to access 'https://me:SYNTHETICMARKER@github.com/demo/repo/': 403", 'SYNTHETICMARKER'),
    ('HTTP 401: gho_SYNTHETICMARKER0000 is not valid', 'gho_SYNTHETICMARKER0000')], ids=['bearer', 'url', 'token'])
def test_what_gh_says_of_a_failure_is_told_without_credentials(monkeypatch, told, secret):
    """Every value here is made up."""
    # Wherever it is: cut at 300 characters first, a part of a credential is in no form that is known.
    for before in range(301):
        gh_fails(monkeypatch, 'x' * before + ' ' + told)
        with pytest.raises(GitHubError) as failed:
            GitHub('gh').issue('demo/repo', 1)
        said = str(failed.value)
        assert said.startswith('gh issue view exited 1: ')
        assert not [part for part in ('SYNTH', secret[:5]) if part in said], (before, said)


def test_the_common_reason_of_gh_is_told_as_it_was(monkeypatch):
    why = 'GraphQL: Could not resolve to a PullRequest with the number of 7. (repository.pullRequest)'
    gh_fails(monkeypatch, why + '\n')
    with pytest.raises(GitHubError) as failed:
        GitHub('gh').pull_request('demo/repo', 7)
    assert str(failed.value) == 'gh pr view exited 1: ' + why
    gh_fails(monkeypatch, '', code=4)
    with pytest.raises(GitHubError) as failed:
        GitHub('gh').pull_request('demo/repo', 7)
    assert str(failed.value) == 'gh pr view exited 4: '


def test_what_gh_printed_is_kept_as_it_was_when_it_fails(monkeypatch):
    """The reading of GraphQL takes from it the part that came: neither filtered, nor cut, nor in one line."""
    body = 'Authorization: Bearer SYNTHETICMARKER\n' + 'x' * 400
    answer = {'errors': [{'message': 'part of it failed'}], 'data': {'repository': {'nameWithOwner': 'demo/repo', 'pullRequest': {
        'number': 7, 'headRefOid': 'h', 'baseRefOid': 'b', 'comments': {
            'totalCount': 1, 'pageInfo': {'hasNextPage': False, 'endCursor': None}, 'nodes': [{
                'id': 'IC_1', 'fullDatabaseId': '11', 'url': 'https://github.com/demo/repo/pull/7#issuecomment-11', 'body': body,
                'createdAt': '2026-01-01T00:00:00Z', 'includesCreatedEdit': False, 'author': {'login': 'me'}}]}}}}}
    printed = json.dumps(answer, indent=1) + '\n'
    gh_fails(monkeypatch, 'gh: part of it failed, with Bearer SYNTHETICMARKER', printed)
    with pytest.raises(GitHubError) as failed:
        GitHub('gh')._run(['gh', 'api', 'graphql'])
    assert failed.value.output == printed
    page = next(GitHub('gh')._pages('demo/repo', 7, COMMENT))
    assert [item.body for item in page.items] == [body]
    assert 'part of it failed' in page.why and 'SYNTHETICMARKER' not in page.why
