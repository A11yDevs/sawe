from datetime import datetime, timezone, timedelta
from pathlib import Path
import json, os, shutil, subprocess
import pytest
from sawe import Action
from sawe.journal import Journal, JournalError
from sawe.opa import OPA
from sawe_orca.adapter import OrcaDomain, load_config, operation_key, reconcile_operations
from sawe_orca.github import GitHub
from sawe_orca.orca import Orca
from orca_fixtures import shown


@pytest.fixture
def cfg():
    return dict(repository='demo/repo', issue=1, task_id='task_abc', worktree='identity:abc',
                agent='codex', model='test-model', approved=True,
                expires_at=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
                single_launch_within_global_limit=True, model_and_account_verified=True,
                dependencies_and_exclusive_worktree_verified=True)


def clients(cfg, workers=None, calls=None):
    workers = workers or []

    def orca_runner(args):
        if 'worker-start' in args:
            if calls is not None:
                calls.append(args)
            return {'ok': True, 'result': {'dispatchId': 'd1', 'taskId': cfg['task_id']}}
        if 'worktree' in args:
            return shown(args)
        if 'worker-list' in args:
            return {'ok': True, 'result': {'workers': workers}}
        return {'ok': True, 'result': {}}

    def gh_runner(args):
        return {'state': 'OPEN', 'url': f'https://github.com/{cfg["repository"]}/issues/{cfg["issue"]}'}

    return Orca(runner=orca_runner), GitHub(runner=gh_runner)


def test_dispatch_and_fence(tmp_path, cfg):
    calls = []
    journal = Journal(tmp_path / 'journal.db')
    orca, github = clients(cfg, calls=calls)
    domain = OrcaDomain(cfg, journal, orca, github)
    action = Action('dispatch_developer', domain.target)

    assert all(domain.observe(action).values())
    assert domain.execute(action)['dispatchId'] == 'd1'
    record = journal.by_key(operation_key(cfg, action.name, action.parameters))
    assert record['state'] == 'submitted'
    assert not domain.observe(action)['unused']
    with pytest.raises(JournalError):
        domain.execute(action)
    assert len(calls) == 1


def test_uncertain_fence(tmp_path, cfg):
    def runner(args):
        if 'worktree' in args:
            return shown(args)
        if 'worker-list' in args:
            return {'ok': True, 'result': {'workers': []}}
        raise subprocess.TimeoutExpired('orca', 1)

    journal = Journal(tmp_path / 'journal.db')
    domain = OrcaDomain(cfg, journal, Orca(runner=runner), GitHub(runner=lambda _: {'state': 'OPEN'}))
    action = Action('dispatch_developer', domain.target)
    with pytest.raises(subprocess.TimeoutExpired):
        domain.execute(action)
    record = journal.by_key(operation_key(cfg, action.name, action.parameters))
    assert record['state'] == 'uncertain'
    with pytest.raises(JournalError):
        domain.execute(action)


def test_expired(tmp_path, cfg):
    cfg['expires_at'] = '2000-01-01T00:00:00+00:00'
    orca, github = clients(cfg)
    domain = OrcaDomain(cfg, Journal(tmp_path / 'journal.db'), orca, github)
    assert not domain.observe(Action('dispatch_developer', domain.target))['authorized']


def test_capacity_exhausted(tmp_path, cfg):
    busy = [{'dispatchId': f'd{i}', 'state': 'working', 'liveness': 'running'} for i in range(8)]
    orca, github = clients(cfg, workers=busy)
    domain = OrcaDomain(cfg, Journal(tmp_path / 'journal.db'), orca, github)
    assert not domain.observe(Action('dispatch_developer', domain.target))['capacity_available']


def test_config_rejects_current(tmp_path, cfg):
    cfg['worktree'] = 'current'
    p = tmp_path / 'config.json'
    p.write_text(json.dumps(cfg))
    with pytest.raises(ValueError):
        load_config(p)


def test_reconcile_marks_worker_completed(tmp_path, cfg):
    journal = Journal(tmp_path / 'journal.db')
    orca, github = clients(cfg)
    domain = OrcaDomain(cfg, journal, orca, github)
    domain.execute(Action('dispatch_developer', domain.target))
    workers = [{'dispatchId': 'd1', 'taskId': cfg['task_id'], 'state': 'succeeded', 'liveness': 'exited'}]
    observations = reconcile_operations(journal, Orca(runner=lambda args: {'ok': True, 'result': {'workers': workers}}))
    assert observations[0]['reconciled'] == 'worker_completed'
    assert journal.pending()[0]['state'] == 'worker_completed'


def test_real_opa(tmp_path, cfg):
    if not shutil.which('opa'):
        if os.getenv('SAWE_REQUIRE_OPA'):
            pytest.fail('OPA required by CI')
        pytest.skip('OPA not installed')
    orca, github = clients(cfg)
    domain = OrcaDomain(cfg, Journal(tmp_path / 'journal.db'), orca, github)
    action = Action('dispatch_developer', domain.target)
    policy = OPA(Path(__file__).parents[1] / 'tests/fixtures/domains/orca-pilot/policies/guard.rego',
                 'data.sawe.pilot.decision')
    facts = domain.observe(action)
    assert all(isinstance(v, bool) for v in facts.values())
    assert policy.evaluate(action, facts).allowed
    for key in facts:
        assert not policy.evaluate(action, {**facts, key: False}).allowed, key


def test_concurrent_cooperating_calls(tmp_path, cfg):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    barrier = Barrier(2)
    calls = []

    def attempt():
        orca, github = clients(cfg, calls=calls)
        domain = OrcaDomain(cfg, Journal(tmp_path / 'journal.db'), orca, github)
        barrier.wait(timeout=5)
        try:
            domain.execute(Action('dispatch_developer', domain.target))
            return 'submitted'
        except JournalError:
            return 'denied'

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: attempt(), range(2)))
    assert sorted(results) == ['denied', 'submitted']
    assert len(calls) == 1
