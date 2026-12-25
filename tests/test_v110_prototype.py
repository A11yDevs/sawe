"""PROTOTYPE of the 1.1 specification: the listing, the grant of one review, and the permissions of its agent."""
import json
import os
import subprocess
import sys

import pytest

from orca_fixtures import worktree
from sawe.authorization import parameters_digest
from sawe_orca import permissions
from sawe_orca.orca import Orca, OrcaScope
from sawe_orca.permissions.hook import answer
from test_dispatch_contracts_and_pilot import AGENT, Yard, architect, argv, material
from test_documents import needs_opa
from test_managed import OPERATIONS
from test_review_receipt import written
from test_v080_frente_a import Scoped, denied, scoped_grant, submitted

BOTH = ['dispatch_reviewer', 'publish_review']


@pytest.fixture
def yard(tmp_path, capsys):
    return Scoped(tmp_path, capsys)


def fake(tmp_path, body):
    program = tmp_path / 'orca'
    program.write_text(f'#!{sys.executable}\nimport json, os, sys\n{body}')
    program.chmod(0o755)
    return str(program)


ANSWER = ("print(json.dumps({'ok': True, 'result': {'workers': [], 'scope': {'source': 'all' if (%s) else 'bound'},"
          " 'page': {'limit': 100, 'total': 0, 'hasMore': False, 'nextCursor': None}}}))")


@pytest.mark.parametrize('of_all', ["os.getcwd() == '/' and 'ORCA_TERMINAL_HANDLE' not in os.environ",
                                    "os.environ.get('ORCA_STRUCTURED_SESSION') == '1'"])
def test_A_the_inventory_is_of_all_from_inside_a_worktree(tmp_path, monkeypatch, of_all):
    monkeypatch.setenv('ORCA_TERMINAL_HANDLE', 'term_1')
    monkeypatch.setenv('ORCA_USER_DATA_PATH', '/other')
    monkeypatch.chdir(tmp_path)
    kept = "os.environ['ORCA_USER_DATA_PATH'] == '/other'"
    assert Orca(fake(tmp_path, ANSWER % f'{kept} and {of_all}')).inventory().active == []
    with pytest.raises(OrcaScope):
        Orca(fake(tmp_path, ANSWER % 'False')).inventory()


@needs_opa
def test_A_a_denied_dispatch_says_that_orca_listed_one_run(yard):
    yard.scope = 'bound'
    yard.authorize()
    denied(yard, *argv(), reason='ORCA_ONE_RUN_ONLY')
    assert yard.started == []


@needs_opa
def test_B_one_grant_of_one_purpose_dispatches_and_publishes_its_review(yard):
    grant = scoped_grant(BOTH, purposes=['technical_review'])
    yard.grants(grant)
    dispatch = submitted(yard, *argv())
    code, out = yard.publish_with(dispatch, written(), {**grant, 'authority_id': 'another'})
    assert code == 2 and 'UNAUTHORIZED_PUBLICATION' in out['reasons'] and yard.posted == []
    code, out = yard.publish_with(dispatch, written(), {**grant, 'purposes': ['architectural_review']})
    assert code == 2 and yard.posted == []
    code, out = yard.publish_with(dispatch, written(), {**grant, 'expires_at': '2000-01-01T00:00:00Z'})
    assert code == 2 and yard.posted == []
    code, out = yard.publish_with(dispatch, written(), grant)
    assert code == 0 and out['receipt']['outcome'] == 'answered' and len(yard.posted) == 1


@needs_opa
def test_B_a_grant_of_one_purpose_dispatches_no_other(tmp_path, capsys):
    office = architect(Scoped(tmp_path, capsys))
    office.grants(scoped_grant(['dispatch_architect'], purposes=['reassessment']))
    denied(office, *argv('architectural_review'))


# C ------------------------------------------------------------------------------------------------------------------

SET = {'schema': permissions.SCHEMA, 'other': 'deny', 'hours': 8, 'read': [], 'write': ['review.md', '.scratch'],
       'run': [['bin/validate', 'review.md']]}
REF = {'name': 'review', 'sha256': parameters_digest(SET)}


@pytest.fixture
def ruled(yard, tmp_path, monkeypatch):
    """A yard whose technical review has a permission set, and whose agent can be given one."""
    monkeypatch.setitem(permissions.HOOKED, AGENT, permissions.HOOKED['antigravity'])
    config = json.loads((yard.path / 'profiles/p.json').read_text())['config']
    operations = json.loads(json.dumps(config['operations']))
    operations['permission_sets'] = {'review': SET}
    operations['purposes']['technical_review']['permissions'] = 'review'
    yard.with_config(operations=operations)
    yard.tree = tmp_path / 'tree'
    yard.tree.mkdir()
    yard.trees = [worktree(path=str(yard.tree))]
    yard.argv = argv(**{'--worktree': f'id:repo::{yard.tree}'})
    yard.asked_for = material(worktree=f'id:repo::{yard.tree}', permissions=REF)
    return yard


def ask(yard, command=None, now=None, tool='run_command', **args):
    import time
    args = {'CommandLine': command} if command else args
    return answer(yard.path / 'state', {'toolCall': {'name': tool, 'args': args}, 'workspacePaths': [str(yard.tree)]},
                  now or time.time())['decision']


@needs_opa
def test_C_a_dispatch_needs_its_set_authorized_and_applied(ruled):
    ruled.authorize(asked=material(worktree=f'id:repo::{ruled.tree}'))
    permissions.apply(ruled.path / 'state', ruled.tree)
    denied(ruled, *ruled.argv)  # authorized without the set
    ruled.authorize(asked=ruled.asked_for)
    (ruled.tree / '.agents/hooks.json').unlink()
    denied(ruled, *ruled.argv, reason='PERMISSIONS_NOT_APPLIED')
    permissions.apply(ruled.path / 'state', ruled.tree)
    dispatch = submitted(ruled, *ruled.argv)
    assert ruled.expected(dispatch)['permissions'] == {'ref': REF, 'set': SET}


@needs_opa
def test_C_a_scoped_grant_names_the_set(ruled):
    permissions.apply(ruled.path / 'state', ruled.tree)
    ruled.grants(scoped_grant())
    denied(ruled, *ruled.argv)
    ruled.grants(scoped_grant(permissions=[REF]))
    submitted(ruled, *ruled.argv)


@needs_opa
def test_C_the_hook_answers_only_while_the_operation_is_open(ruled):
    import time
    assert ask(ruled, 'git status') == 'allow'  # no operation: the usual flow, and nothing approved
    ruled.authorize(asked=ruled.asked_for)
    permissions.apply(ruled.path / 'state', ruled.tree)
    dispatch = submitted(ruled, *ruled.argv)
    for command, told in [('git status', 'auto_approve'), ('bin/validate review.md', 'auto_approve'), ('bin/validate other', 'deny'),
                          ('gh pr merge 1', 'deny'), ('git push origin x', 'deny'), ('git diff | tee x', 'deny'),
                          ('cat ~/.ssh/id_rsa', 'deny'), ('echo $(id)', 'deny')]:
        assert ask(ruled, command) == told, command
    assert ask(ruled, tool='write_file', Path='review.md') == 'auto_approve'
    assert ask(ruled, tool='write_file', Path='src/x.py') == 'deny'
    assert ask(ruled, tool='write_file', Path='.agents/hooks.json') == 'deny'
    assert ask(ruled, 'git status', now=time.time() + 9 * 3600) == 'allow'
    lines = [json.loads(x) for x in (ruled.path / 'state/permissions.jsonl').read_text().splitlines()]
    assert lines[0]['answer'] == 'allowed' and lines[2]['answer'] == 'deny' and lines[2]['why']
    ruled.ends(dispatch)
    assert ask(ruled, 'git status') == 'allow', ruled.record(dispatch)['state']


@needs_opa
def test_C_the_hook_as_a_process(ruled):
    ruled.authorize(asked=ruled.asked_for)
    path = permissions.apply(ruled.path / 'state', ruled.tree)
    submitted(ruled, *ruled.argv)
    command = json.loads(path.read_text())[permissions.MARK]['PreToolUse'][0]['hooks'][0]['command']
    asked = {'toolCall': {'name': 'run_command', 'args': {'CommandLine': 'git status'}}, 'workspacePaths': [str(ruled.tree)]}
    for text, told in ((json.dumps(asked), 'auto_approve'), ('not json', 'force_ask')):
        done = subprocess.run(command, shell=True, input=text, capture_output=True, text=True, cwd=ruled.tree, timeout=20)
        assert json.loads(done.stdout)['decision'] == told, done


def test_C_a_profile_without_sets_changes_nothing():
    assert permissions.of({'operations': OPERATIONS}, 'technical_review', 'antigravity') is None


@pytest.mark.parametrize('rows, told', [(0, '0 operations'), (1, ''), (2, '2 operations')])
def test_C_the_hook_answers_for_one_operation_alone(rows, told, tmp_path):
    from sawe_orca.permissions.hook import standing
    row = {'operation_id': 'op_1', 'state': 'submitted', 'created_at': 0.0, 'expectation': json.dumps(
        {'execution': {'worktree': f'repo::{tmp_path}'}, 'permissions': {'ref': REF, 'set': SET}})}
    journal = type('J', (), {'pending': lambda self: [row] * rows})()
    given, why = standing(journal, str(tmp_path), 1.0)
    assert (given is not None) == (rows == 1) and why.startswith(told)
