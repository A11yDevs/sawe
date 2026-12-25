from datetime import datetime, timezone, timedelta
from pathlib import Path
import json, os, shutil, subprocess
import pytest
from sawe import Action
from sawe.journal import Journal, JournalError
from sawe.opa import OPA
from sawe_orca.adapter import OrcaDomain, load_config, operation_key, reconcile_operations
from sawe_orca.github import GitHub
from sawe_orca.orca import Orca, OrcaError
from orca_fixtures import listing, shown, workers_answer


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
            return workers_answer(args, workers)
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
            return workers_answer(args)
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
    observations = reconcile_operations(journal, Orca(runner=listing(workers)))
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


# P072-R2 and R3: how Orca is run, and what its failures say -----------------------------------

class Ran:
    """``subprocess.run`` as ``Orca._run`` calls it: what it was given, and an answer."""

    def __init__(self, returncode=0, stdout='{"ok": true, "result": {}}', stderr=''):
        self.answer, self.calls = subprocess.CompletedProcess([], returncode, stdout, stderr), []

    def __call__(self, args, **kwargs):
        self.calls.append((args, kwargs))
        return self.answer


BOUND = {'ORCA_AGENT_SESSION_ID': 'sess_1', 'ORCA_AGENT_SESSION_SPAWN_TOKEN': 'spawn_1', 'KEPT': 'yes'}


def test_V6_the_list_of_workers_is_read_without_the_binding_to_a_run(monkeypatch):
    for key, value in BOUND.items():
        monkeypatch.setenv(key, value)
    ran = Ran()
    monkeypatch.setattr(subprocess, 'run', ran)
    Orca()._run(['orca', 'orchestration', 'worker-list', '--json'])
    env = ran.calls[0][1]['env']
    assert 'ORCA_AGENT_SESSION_ID' not in env and 'ORCA_AGENT_SESSION_SPAWN_TOKEN' not in env
    assert env['KEPT'] == 'yes' and env == {k: v for k, v in os.environ.items() if k not in BOUND or k == 'KEPT'}


@pytest.mark.parametrize('args', [['orchestration', 'worker-start', '--task', 't'], ['orchestration', 'worker-show', '--dispatch', 'd'],
                                  ['worktree', 'show', '--worktree', 'id:x']])
def test_V6_every_other_command_keeps_its_environment(monkeypatch, args):
    for key, value in BOUND.items():
        monkeypatch.setenv(key, value)
    ran = Ran()
    monkeypatch.setattr(subprocess, 'run', ran)
    Orca()._run(['orca', *args])
    (_, kwargs), = ran.calls
    assert 'env' not in kwargs and 'cwd' not in kwargs and os.environ['ORCA_AGENT_SESSION_ID'] == 'sess_1'


def test_V6_a_list_of_one_run_is_still_refused():
    orca = Orca(runner=lambda args: workers_answer(args, [], scope='bound'))
    with pytest.raises(OrcaError, match='one Run, not all'):
        orca.inventory()


FAILED = '{"ok": false, "error": {"code": "no_active_sender_terminal", "message": "No sender terminal"}}'


def test_V7_the_code_and_message_it_answered_are_said(monkeypatch):
    monkeypatch.setattr(subprocess, 'run', Ran(1, FAILED, ''))
    with pytest.raises(OrcaError) as failed:
        Orca()._run(['orca', 'orchestration', 'worker-start', '--task', 't'])
    assert failed.value.code == 'no_active_sender_terminal'
    assert 'no_active_sender_terminal' in str(failed.value) and 'No sender terminal' in str(failed.value)


def test_V7_what_it_wrote_to_stderr_comes_first(monkeypatch):
    monkeypatch.setattr(subprocess, 'run', Ran(1, FAILED, 'it broke'))
    with pytest.raises(OrcaError) as failed:
        Orca()._run(['orca', 'orchestration', 'worker-start'])
    assert failed.value.code == 'no_active_sender_terminal' and str(failed.value).endswith(': it broke')
    assert 'No sender terminal' not in str(failed.value)


@pytest.mark.parametrize('stdout', ['not json SECRET_STDOUT', '[1, "SECRET_STDOUT"]', '{"error": "SECRET_STDOUT"}',
                                    '{"error": {"code": 7, "message": 7, "x": "SECRET_STDOUT"}}', '{"error": {"message": "  "}}',
                                    '{"error": null, "SECRET_STDOUT": 1}', '', '"SECRET_STDOUT"'])
def test_V7_anything_else_it_answered_is_not_said(monkeypatch, stdout):
    monkeypatch.setattr(subprocess, 'run', Ran(1, stdout, ''))
    with pytest.raises(OrcaError) as failed:
        Orca()._run(['orca', 'orchestration', 'worker-start'])
    assert failed.value.code is None and 'SECRET_STDOUT' not in str(failed.value)
    assert str(failed.value) == 'orca orchestration worker-start exited 1: '


def test_V7_a_long_message_is_cut(monkeypatch):
    monkeypatch.setattr(subprocess, 'run', Ran(2, json.dumps({'error': {'code': 'c', 'message': 'm' * 1000}}), ''))
    with pytest.raises(OrcaError) as failed:
        Orca()._run(['orca', 'orchestration', 'worker-start'])
    assert str(failed.value) == 'orca orchestration worker-start exited 2 (c): ' + 'm' * 300
