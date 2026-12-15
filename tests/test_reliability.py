import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Barrier

import pytest

from sawe import Action
from sawe.journal import CapacityError, Journal, JournalError
from sawe.layout import default_config_root, default_state_root
from sawe.profile import ProjectProfile
from sawe_orca.adapter import OrcaDomain, operation_key, reconcile_operations
from sawe_orca.github import GitHub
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
        if 'worker-list' in args:
            return {'ok': True, 'result': {'workers': workers or []}}
        return {'ok': True, 'result': {}}
    return run


def github_runner(_):
    return {'state': 'OPEN'}


# --- Inventário inválido -------------------------------------------------

def test_invalid_inventory_is_rejected():
    orca = Orca(runner=lambda args: {'ok': True, 'result': {'workers': [{'dispatchId': 'x'}]}})
    with pytest.raises(OrcaError, match='invalid worker inventory'):
        orca.workers()


def test_invalid_inventory_blocks_capacity(tmp_path):
    orca = Orca(runner=lambda args: {'ok': True, 'result': {'workers': [{'state': 'working'}]}})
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
    with pytest.raises(ValueError, match='another profile'):
        runtime.capability('orca', 'dispatch_developer', {}, profile=profile,
                           authorization=authorization, parameters={},
                           journal=Journal(tmp_path / 'j.db'))


def test_parameters_digest_binding(tmp_path):
    runtime = OrcaRuntime(orca=Orca(runner=orca_runner()), github=GitHub(runner=github_runner))
    profile = ProjectProfile(name='alpha', file=tmp_path / 'p.json', domain='demo',
                             config={'repository': 'demo/repo', 'issue': 1})
    authorization = {'parameters_digest': 'wrong', 'approved': True,
                     'expires_at': (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}
    with pytest.raises(ValueError, match='other parameters'):
        runtime.capability('orca', 'dispatch_developer', {}, profile=profile,
                           authorization=authorization, parameters={},
                           journal=Journal(tmp_path / 'j.db'))


# --- Identidade semântica x tentativas -----------------------------------

def test_operation_key_ignores_model_and_agent():
    first = operation_key(cfg(model='model-a', agent='codex'), 'dispatch_developer', {})
    second = operation_key(cfg(model='model-b', agent='pi'), 'dispatch_developer', {})
    assert first == second


def test_attempts_are_separate_from_operation(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    record, _ = journal.reserve(operation_key='k', capability='c', target='t')
    first = journal.begin_attempt(record['operation_id'])
    second = journal.begin_attempt(record['operation_id'])
    assert first != second
    journal.finish_attempt(first, 'uncertain', detail='timeout')
    rows = journal.attempts(record['operation_id'])
    assert [r['number'] for r in rows] == [1, 2]
    assert rows[0]['state'] == 'uncertain'
    assert journal.get(record['operation_id'])['attempt'] == 2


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
    with pytest.raises(JournalError, match='worktree busy'):
        second.execute(Action('dispatch_developer', 'demo/repo#2'))


# --- Reconciliação ambígua e recuperação ---------------------------------

def test_ambiguous_reconciliation_does_not_pick(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    domain = OrcaDomain(cfg(), journal, Orca(runner=orca_runner()), GitHub(runner=github_runner))
    domain.execute(Action('dispatch_developer', 'demo/repo#1'))
    workers = [{'dispatchId': 'd1', 'taskId': 't', 'state': 'succeeded', 'liveness': 'exited'},
               {'dispatchId': 'd1', 'taskId': 't2', 'state': 'failed', 'liveness': 'exited'}]
    observations = reconcile_operations(journal, Orca(runner=lambda args: {'ok': True, 'result': {'workers': workers}}))
    assert observations[0]['orca'] == 'ambiguous'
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
    observations = reconcile_operations(reopened, Orca(runner=lambda args: {'ok': True, 'result': {'workers': workers}}))
    assert observations[0]['reconciled'] == 'worker_completed'


def test_uncertain_without_receipt_is_not_matched(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    domain = OrcaDomain(cfg(), journal, Orca(runner=orca_runner(fail_start=True)), GitHub(runner=github_runner))
    with pytest.raises(subprocess.TimeoutExpired):
        domain.execute(Action('dispatch_developer', 'demo/repo#1'))
    workers = [{'dispatchId': 'd1', 'taskId': 'task_abc', 'state': 'succeeded', 'liveness': 'exited'}]
    observations = reconcile_operations(journal, Orca(runner=lambda args: {'ok': True, 'result': {'workers': workers}}))
    # No exact dispatch identity was observed: nothing is selected.
    assert observations[0]['orca'] == 'not_found'
    assert journal.pending()[0]['state'] == 'uncertain'


# --- Migração do journal antigo -----------------------------------------

def test_legacy_journal_is_preserved_on_migration(tmp_path):
    legacy = tmp_path / 'journal.json'
    legacy.write_text(json.dumps({'status': 'uncertain', 'target': 'demo/repo#9', 'receipt': {'dispatchId': 'd9'}}))
    journal = Journal(tmp_path / 'journal.db')
    record = journal.migrate_legacy(legacy)
    assert legacy.is_file()
    assert record['state'] == 'uncertain'
    assert journal.migrate_legacy(legacy)['operation_id'] == record['operation_id']  # idempotent
    assert len(journal.pending()) == 1


# --- XDG ----------------------------------------------------------------

def test_xdg_directories(monkeypatch, tmp_path):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'config'))
    monkeypatch.setenv('XDG_STATE_HOME', str(tmp_path / 'state'))
    assert default_config_root() == tmp_path / 'config/sawe'
    assert default_state_root() == tmp_path / 'state/sawe'
