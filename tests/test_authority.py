"""What the Coordinator may run, and what stops a live dispatch when a permission does not (spec 0.2.1, 2.2 and 3).

The rules are matched here as the runtime does, on the text of one command. How it
splits a compound command is its own: that was tried in OpenCode itself, isolated.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from acp_fixtures import define_domain
from orca_fixtures import shown, workers_answer
from sawe.authorization import parameters_digest
from sawe.cli import main
from sawe.journal import Journal
from sawe.profile import load_profile
from sawe_dev.operations import compliance_rules, purpose
from sawe_orca.orca import Orca
from sawe_orca.runtime import OrcaRuntime
from sawe_orca.transcript import ALLOWED, DENIED, evaluate
from test_documents import needs_opa
from test_reliability import GitHub, github_runner

INTEGRATION = Path(__file__).parents[1] / 'integration'
RULES = json.loads((INTEGRATION / 'opencode/coordinator-sawe.json').read_text())
PROFILES = ('acessilia-observe', 'acessilia-toolbox-observe')
# The commands that the file opened until C3a, and none of them now but the help.
MAY = ('--help', 'status', 'doctor', 'reconcile', 'next o/r#1 --profile p --compact', 'check o/r#1 --profile p',
       'domain list', 'profile show p', 'operation register o/r#1 --profile p --dispatch ctx_1 --purpose correction',
       'operation track ctx_1 --profile p', 'operation associate ctx_1 --profile p --pr 1', 'operation show ctx_1')
MAY_NOT = ('dispatch o/r#1 --profile p', 'dispatch o/r#1 --profile p --live', 'dispatch o/r#1 --liv',
           'dispatch o/r#1 --li""ve', 'dispatch', 'operation close ctx_1 --profile p --reason r', 'operation recover op_1 --profile p --not-started --reason r',
           'operation close op_1 --profile p --undelivered d1 --reason r',
           'operation close op_1 --profile p --unanswered call_1 --reason r', 'operation abandon ctx_1',
           'operation', '--config-dir /x dispatch o/r#1 --live', '--authorization a.json check o/r#1',
           'check o/r#1 --authorization a.json', 'check o/r#1 --config a.json', 'next o/r#1 --config-dir /x',
           'operation register o/r#1 --state-dir /x', 'next o/r#1 > pilot.json', 'document export r --live', 'other one')


def effect(command):
    everything = {'action': '*', 'resource': '*', 'effect': 'deny'}  # the Coordinator starts from here
    return next(iter(evaluate([everything, *RULES], [{'action': 'shell', 'resource': command}]).values()))


def test_the_coordinator_observes_and_records_and_nothing_else():
    """By name, and with no command (SEP-0005, C3a part 1; the rest is in test_coordinator_rules.py)."""
    assert effect("sawe --profile PROFILE workflow.status@1 '{}'") == effect("sawe --profile PROFILE --mode execute workflow.next@1 '{}'") == ALLOWED
    assert {c: effect(f'sawe {c}') for c in MAY} == {**dict.fromkeys(MAY, DENIED), '--help': ALLOWED}
    assert {c: effect(f'sawe {c}') for c in MAY_NOT} == dict.fromkeys(MAY_NOT, DENIED)
    for other in ('/x/bin/sawe status', 'python -m sawe_orca.cli status', 'python -m sawe_orca.grants settle op_1 --profile p --output g.json',
                  'python -m sawe_orca.grants publish op_1 --profile p --body-file t.md --output g.json', 'env sawe status', 'uv tool run sawe status'):
        assert effect(other) == DENIED
    assert not {'sawe *', 'sawe operation *', '*'} & {r['resource'] for r in RULES if r['effect'] == 'allow'}


@pytest.mark.parametrize('name', PROFILES)
def test_versioned_profiles_follow_every_purpose(name):
    config = load_profile(INTEGRATION / f'profiles/{name}.json').config
    purposes = {p: purpose(config, p) for p in config['operations']['purposes']}
    assert set(purposes) == {'implementation', 'correction', 'technical_review', 'architectural_review', 'reassessment'}
    assert {p for p, spec in purposes.items() if spec['writes']} == {'implementation', 'correction'}
    rules = compliance_rules(config, [])
    assert not any('violated' in accepted for checks in rules.values() for accepted in checks.values())
    assert config['operations'] == load_profile(INTEGRATION / f'profiles/{PROFILES[0]}.json').config['operations']


MATERIAL = {'repository': 'demo/repo', 'issue': 1, 'task_id': 'task_abc', 'worktree': 'identity:a', 'agent': 'pi', 'model': 'm'}
WRONG = {
    'none': None,
    'not approved': {'approved': False},
    'expired': {'expires_at': '2000-01-01T00:00:00+00:00'},
    'another profile': {'profile': 'q'},
    'another target': {'target': 'demo/repo#2'},
    'another capability': {'capabilities': ['abandon_operation']},
    'other parameters': {'parameters_digest': 'x'},
}


@needs_opa
@pytest.mark.parametrize('wrong', [*WRONG, None])
def test_a_live_dispatch_needs_its_authorization_whatever_the_policy_says(tmp_path, capsys, wrong):
    """With a policy that allows everything, so that nothing else could be the one to refuse."""
    define_domain(tmp_path)
    (tmp_path / 'domains/d/guard.rego').write_text('package t\ndecision := {"allow": true, "reasons": []}\n')
    (tmp_path / 'profiles').mkdir()
    (tmp_path / 'profiles/p.json').write_text(json.dumps(
        {'schema_version': 1, 'name': 'p', 'domain': 'd', 'config': MATERIAL}))
    valid = {'approved': True, 'authority_id': 'a', 'profile': 'p', 'target': 'demo/repo#1',
             'capabilities': ['dispatch_developer'], 'parameters_digest': parameters_digest(MATERIAL),
             'expires_at': (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()}
    if wrong != 'none':
        (tmp_path / 'pilot.json').write_text(json.dumps({**valid, **WRONG.get(wrong, {})}))
    started = []

    def orca(args):
        if 'worker-start' in args:
            started.append(args)
            return {'ok': True, 'result': {'dispatchId': 'd1', 'taskId': 't'}}
        return shown(args) if 'worktree' in args else workers_answer(args)
    code = main(['--config-dir', str(tmp_path), '--state-dir', str(tmp_path / 's'), 'dispatch', 'demo/repo#1',
                 '--profile', 'p', '--live'],
                runtimes=[OrcaRuntime(orca=Orca(runner=orca), github=GitHub(runner=github_runner))])
    out = capsys.readouterr().out
    if wrong is None:  # the same, with its authorization: the refusals above are not for another reason
        assert code == 0 and len(started) == 1, out
        return
    assert code and not started, out
    assert all(r['state'] == 'not_committed' and r['attempt'] == 0 for r in Journal(tmp_path / 's/journal.db').pending())
