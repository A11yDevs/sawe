from datetime import datetime, timezone, timedelta
from pathlib import Path
import json, os, shutil, subprocess
import pytest
from sawe import Action
from sawe.opa import OPA
from sawe_orca.adapter import OrcaDomain, load_config
from sawe_orca.local import Journal

@pytest.fixture
def cfg():
    return dict(repository='demo/repo',issue=1,task_id='task_abc',worktree='identity:abc',agent='codex',model='test-model',approved=True,expires_at=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat(),single_launch_within_global_limit=True,model_and_account_verified=True,dependencies_and_exclusive_worktree_verified=True)


def test_dispatch_and_fence(tmp_path,cfg):
    calls=[]
    def runner(args):
        calls.append(args)
        if args[0]=='gh': return {'state':'OPEN'}
        return {'ok':True,'result':{'dispatchId':'d1'}}
    j=Journal(tmp_path); d=OrcaDomain(cfg,j,runner); a=Action('dispatch_developer',d.target)
    with j.locked():
        assert all(d.observe(a).values())
        assert d.execute(a)['dispatchId']=='d1'
        assert not d.observe(a)['unused']
        with pytest.raises(RuntimeError): d.execute(a)
    assert sum('worker-start' in c for c in calls)==1
    assert j.read()['status']=='receipt_received'


def test_uncertain_fence(tmp_path,cfg):
    def fail(_): raise subprocess.TimeoutExpired('orca', 1)
    j=Journal(tmp_path); d=OrcaDomain(cfg,j,fail)
    with j.locked():
        with pytest.raises(subprocess.TimeoutExpired): d.execute(Action('dispatch_developer',d.target))
        assert j.read()['status']=='uncertain'
        with pytest.raises(RuntimeError): d.execute(Action('dispatch_developer',d.target))


def test_expired(tmp_path,cfg):
    cfg['expires_at']='2000-01-01T00:00:00+00:00'
    def runner(args): return {'state':'OPEN'} if args[0]=='gh' else {'ok':True,'result':{}}
    d=OrcaDomain(cfg,Journal(tmp_path),runner)
    assert not d.observe(Action('dispatch_developer',d.target))['authorized']


def test_config_rejects_current(tmp_path,cfg):
    cfg['worktree']='current'; p=tmp_path/'config.json'; p.write_text(json.dumps(cfg))
    with pytest.raises(ValueError): load_config(p)


def test_real_opa(tmp_path,cfg):
    if not shutil.which('opa'):
        if os.getenv('SAWE_REQUIRE_OPA'): pytest.fail('OPA required by CI')
        pytest.skip('OPA not installed')
    def runner(args): return {'state':'OPEN'} if args[0]=='gh' else {'ok':True,'result':{}}
    d=OrcaDomain(cfg,Journal(tmp_path),runner); a=Action('dispatch_developer',d.target)
    policy=OPA(Path(__file__).parents[1]/'tests/fixtures/domains/orca-pilot/policies/guard.rego','data.sawe.pilot.decision')
    facts=d.observe(a)
    assert policy.evaluate(a,facts).allowed
    for key in facts:
        assert not policy.evaluate(a,{**facts,key:False}).allowed


def test_concurrent_cooperating_calls(tmp_path,cfg):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    barrier=Barrier(2)
    calls=[]
    def runner(args):
        if args[0]=='gh': return {'state':'OPEN'}
        if 'worker-start' in args: calls.append(args)
        return {'ok':True,'result':{'dispatchId':'d1'}}
    def attempt():
        j=Journal(tmp_path); d=OrcaDomain(cfg,j,runner); a=Action('dispatch_developer',d.target)
        barrier.wait(timeout=3)
        with j.locked():
            if not d.observe(a)['unused']: return 'denied'
            d.execute(a)
            return 'submitted'
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _: attempt(),range(2)))
    assert sorted(results)==['denied','submitted']
    assert len(calls)==1
