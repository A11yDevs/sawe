import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from sawe.work_unit import ResourceRef
from before_140 import bare
from sawe.journal import CapacityError, Journal, JournalError
from orca_fixtures import listing
from sawe.layout import default_config_root, default_state_root
from sawe_dev.published import COMMENT
from sawe_orca.reconciliation import reconcile_operations
from sawe_orca.github import GitHub, GitHubError
from sawe_orca.orca import Orca, OrcaError


def github_runner(_):
    return {'state': 'OPEN'}


def no_answer():
    raise subprocess.TimeoutExpired('orca', 1)


# --- Inventário inválido -------------------------------------------------

def test_invalid_inventory_is_rejected():
    orca = Orca(runner=listing([{'dispatchId': 'x'}]))
    with pytest.raises(OrcaError, match='invalid worker inventory'):
        orca.inventory()


# --- Autorização cruzada -------------------------------------------------

# --- Identidade semântica x tentativas -----------------------------------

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
        barrier.wait(timeout=5)
        try:
            bare(journal, issue, place=('local', f'/w/{issue}'), limit=1)
            return 'submitted'
        except CapacityError:
            return 'capacity'

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, (1, 2)))
    assert sorted(results) == ['capacity', 'submitted']


def test_worktree_is_exclusive(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    bare(journal, 1)
    with pytest.raises(JournalError, match='resource busy'):
        bare(journal, 2)


# --- Reconciliação ambígua e recuperação ---------------------------------

def test_ambiguous_reconciliation_does_not_pick(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    bare(journal)
    another = {'dispatchId': 'd2', 'taskId': 't2', 'state': 'failed', 'liveness': 'exited'}
    observations = reconcile_operations(journal, Orca(runner=lambda args: {'ok': True, 'result': another}))
    assert observations[0]['orca'] == 'unavailable' and 'another dispatch' in observations[0]['detail']
    assert 'reconciled' not in observations[0]
    assert journal.get(observations[0]['operation_id'])['state'] == 'submitted'


def test_recovery_after_interruption(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    bare(journal)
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
    with pytest.raises(subprocess.TimeoutExpired):
        bare(journal, start=no_answer)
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
    with pytest.raises(subprocess.TimeoutExpired):
        bare(journal, 1, start=no_answer, limit=1)
    with pytest.raises(CapacityError):
        bare(journal, 2, place=('local', '/w/b'), limit=1)


def test_worker_completed_releases_the_slot(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    bare(journal, 1, limit=1)
    workers = [{'dispatchId': 'd1', 'taskId': 'task_abc', 'state': 'succeeded', 'liveness': 'exited'}]
    reconcile_operations(journal, Orca(runner=listing(workers)))
    assert bare(journal, 2, place=('local', '/w/b'), limit=1, start=lambda: {'dispatchId': 'd2'})['dispatchId'] == 'd2'


# --- P1-05: override não escapa da autorização ---------------------------

# --- P1-07: incerteza legada bloqueia o alvo -----------------------------

# --- P2-04: registro explícito de capacidades ----------------------------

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

@pytest.mark.parametrize('liveness,expected', [('running', 'submitted'), ('exited', 'worker_completed')])
def test_reconcile_requires_exited_worker(tmp_path, liveness, expected):
    journal = Journal(tmp_path / 'j.db')
    bare(journal)
    workers = [{'dispatchId': 'd1', 'taskId': 'task_abc', 'state': 'succeeded', 'liveness': liveness}]
    reconcile_operations(journal, Orca(runner=listing(workers)))
    assert journal.pending()[0]['state'] == expected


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
