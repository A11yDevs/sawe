"""What a dispatched agent may do (#107, PR C of 1.1.0): C-01 to C-12 of docs/specs/1.1.0/especificacao.md.

The set in the authorization, in the operation and in the worktree; the hook that agy asks; and ``worker permissions``.
What a set lets do is in ``test_permission_judge``. Orca, GitHub and agy are simulated: no worker is launched.
"""
import hashlib
import json
import os
import stat
import subprocess
import time

import pytest

from orca_fixtures import worktree
from sawe.authorization import parameters_digest
from sawe.journal import Journal
from sawe_orca import adapter, dispatch_pilot, permissions
from sawe_orca.adapter import PurposedDispatch
from sawe_orca.dispatch_pilot import permissions_main, pilot_runtime
from sawe_orca.permissions import hook
from test_dispatch_contracts_and_pilot import DROP, FIXTURE, PurposedKey, REPO, argv, material
from test_documents import needs_opa
from test_grants import desk, unflushed  # noqa: F401 - fixtures of the command that writes an authorization
from test_managed import OPERATIONS
from test_v080_frente_a import Scoped, denied, scoped_grant, submitted

AGY, BARE = 'antigravity', 'pi'  # the second has no adapter
SET = {'schema': permissions.SCHEMA, 'other': 'deny', 'hours': 2, 'groups': ['inspect', 'deliver'], 'read': [],
       'write': ['review.md', '.scratch'], 'run': [['bin/validate', 'review.md']], 'must': ['git status', 'bin/validate review.md']}
REF = {'name': 'review', 'sha256': parameters_digest(SET)}


class Ruled(Scoped):
    """A yard whose technical review has a permission set, with a worktree that is there."""

    def __init__(self, path, capsys):
        super().__init__(path, capsys)
        self.tree, self.state = path / 'tree', path / 'state'
        subprocess.run(['git', 'init', '-q', str(self.tree)], check=True)
        self.trees = [worktree(path=str(self.tree))]
        self.hooks = self.tree / '.agents/hooks.json'
        self.selector = f'id:repo::{self.tree}'
        self.journal
        self.gives(SET)

    def gives(self, given, name='review'):
        operations = json.loads(json.dumps(OPERATIONS))
        operations['contracts'] = ['technical_review']
        operations['permission_sets'] = {'review': given}
        operations['purposes']['technical_review']['permissions'] = name
        self.with_config(operations=operations)

    def argv(self, agent=AGY, **kwargs):
        return argv(**{'--worktree': self.selector, '--agent': agent}, **kwargs)

    def exact(self, agent=AGY, **change):
        self.authorize(asked=material(worktree=self.selector, agent=agent, **{'permissions': REF, **change}))

    def command(self, *args, agent=AGY):
        asked = {'show': ['--purpose', 'technical_review'], 'remove': ['--worktree', self.selector], 'log': []}.get(
            args[0], ['--purpose', 'technical_review', '--worktree', self.selector])
        code = permissions_main([*args, *asked, *(['--agent', agent] if args[0] != 'log' else [])], config_dir=self.path,
                                state_dir=self.state, profile='p', repository=REPO,
                                runtime=pilot_runtime(REPO, **self.transports(), validator=self.validate, runtimes={}))
        return code, json.loads(self.capsys.readouterr().out)

    def applied(self):
        code, out = self.command('apply')
        assert code == 0 and out['status'] == 'applied', out

    def working(self):
        """A reviewer on agy, dispatched with its set."""
        self.exact()
        self.applied()
        return submitted(self, *self.argv())

    def ask(self, command='git status', *, now=None, tool='run_command', paths=None, **args):
        return hook.answer(self.state, {'toolCall': {'name': tool, 'args': args or {'CommandLine': command}},
                                        'workspacePaths': paths or [str(self.tree)]}, now or time.time())

    def told(self, *args, **kwargs):
        return self.ask(*args, **kwargs)['decision']

    def log(self):
        path = self.state / permissions.LOG
        return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


@pytest.fixture
def ruled(tmp_path, capsys):
    return Ruled(tmp_path, capsys)


@pytest.fixture
def yard(ruled):
    """What the fixture ``desk`` of the command that authorizes is about, here."""
    return ruled


# C-01: without sets, nothing changes ------------------------------------------------------------------------------

@needs_opa
def test_C01_without_sets_the_digests_the_key_and_the_record_are_those_of_1_0_0(tmp_path, capsys):
    plain = Scoped(tmp_path, capsys)
    plain.authorize()
    seen = {}

    def digest(asked):
        seen['material'] = parameters_digest(asked)
        return seen['material']
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr('sawe.authorization.parameters_digest', digest)
        dispatch = submitted(plain, *argv())
    assert seen['material'] == '023bcf7d20cec12ff9b18d75de387299e9f4eee8da9f3126d45a9c92ed1b251b'
    assert plain.record(dispatch)['operation_key'] == 'cc6df1ce8500b4b42cb14e397b00359612f4befa18d0284dde85278afbc2322b'
    assert 'permissions' not in plain.expected(dispatch)
    assert plain.dispatch(*argv(live=False))[1].keys() == {'status', 'reasons'}


@pytest.mark.parametrize('purpose', ['technical_review', 'implementation'])
def test_C01_a_purpose_without_a_set_has_none(purpose):
    assert permissions.of({'operations': OPERATIONS}, purpose, AGY) == (None, None)


# C-02: the set is authorized --------------------------------------------------------------------------------------

@needs_opa
def test_C02_an_exact_authorization_has_the_set_in_its_material(ruled):
    ruled.applied()
    ruled.exact(permissions={**REF, 'sha256': '0' * 64})
    denied(ruled, *ruled.argv())
    ruled.authorize(asked=material(worktree=ruled.selector, agent=AGY))
    denied(ruled, *ruled.argv())
    assert ruled.started == []
    ruled.exact()
    submitted(ruled, *ruled.argv())


@needs_opa
@pytest.mark.parametrize('named', [DROP, None, [], {}, 'review', ['review'], [{**REF, 'sha256': '0' * 64}], [{**REF, 'name': 'x'}], REF],
                         ids=['absent', 'null', 'none', 'object', 'text', 'name alone', 'another digest', 'another name', 'not a list'])
def test_C02_a_scoped_authorization_that_does_not_name_the_set_dispatches_nothing(ruled, named):
    ruled.applied()
    ruled.grants(scoped_grant(allowed_agents=[AGY], permissions=named))
    denied(ruled, *ruled.argv())
    assert ruled.started == []


@needs_opa
def test_C02_a_scoped_authorization_that_names_the_set_dispatches(ruled):
    ruled.applied()
    ruled.grants(scoped_grant(allowed_agents=[AGY], permissions=[{'name': 'other', 'sha256': '1' * 64}, REF]))
    submitted(ruled, *ruled.argv())


@needs_opa
def test_C02_the_command_of_one_authorization_shows_the_set_and_names_it(ruled, desk):  # noqa: F811
    code, out, shown = desk(**{'--agent': AGY})
    assert code == 0 and out['permissions'] == REF, out
    assert json.loads(desk.output.read_text())['permissions'] == [REF]
    for seen in (REF['sha256'], permissions.GROUPS['inspect'], '".scratch"', '["bin/validate", "review.md"]', 'refused without asking', '2 h'):
        assert seen in shown, seen
    ruled.grants(json.loads(desk.output.read_text()))
    ruled.applied()
    submitted(ruled, *ruled.argv())


def test_C04_the_command_of_one_authorization_says_when_no_set_is_applied(ruled, desk):  # noqa: F811
    code, out, shown = desk(**{'--agent': BARE})
    assert code == 0 and 'permissions' not in out and 'permissions' not in json.loads(desk.output.read_text())
    assert f'no permission adapter for {BARE}' in shown


def test_R111_05_the_screen_has_every_field_of_a_set():
    given = {'schema': permissions.SCHEMA, 'other': 'ask', 'hours': 3, 'groups': ['setup'], 'read': ['~/r'], 'write': ['w'], 'run': [['r', 'a b']], 'must': ['m x']}
    assert set(given) == permissions._FIELDS
    lines = permissions.described({'ref': REF, 'set': given})
    assert [x.split(None, 1) for x in lines] == [
        ['set', f'"review", sha256 {REF["sha256"]}'], ['group:', f'setup ({permissions.GROUPS["setup"]})'], ['read:', '"~/r"'], ['write:', '"w"'],
        ['run:', '["r", "a b"]'], ['must:', '"m x"'], ['the', 'rest: asked'], ['for:', '3 h from the dispatch']]
    assert permissions.described({'ref': REF, 'set': {**given, 'other': 'deny'}})[-2].endswith('refused without asking')


# C-03: what was authorized is what counts -------------------------------------------------------------------------

@needs_opa
def test_C03_the_profile_changes_nothing_of_an_agent_that_is_working(ruled):
    dispatch = ruled.working()
    assert ruled.expected(dispatch)['permissions'] == {'ref': REF, 'set': SET}
    ruled.gives({**SET, 'groups': [], 'write': ['src']})
    assert ruled.told('git status') == 'auto_approve'
    assert ruled.told(tool='write_file', Path='src/x.py') == 'deny'


# C-04: an agent without an adapter --------------------------------------------------------------------------------

@needs_opa
def test_C04_an_agent_without_an_adapter_is_dispatched_as_before_and_no_cover_is_claimed(ruled):
    ruled.authorize(asked=material(worktree=ruled.selector, agent=BARE))
    code, out = ruled.dispatch(*ruled.argv(BARE, live=False))
    assert code == 0 and out['status'] == 'observed' and out['permissions']['applied'] is False
    assert f'no permission adapter for {BARE}' in out['permissions']['why']
    code, out = ruled.dispatch(*ruled.argv(BARE))
    assert code == 0 and out['permissions']['applied'] is False
    recorded = ruled.expected(out['receipt']['dispatchId'])['permissions']
    assert recorded == out['permissions'] and 'set' not in recorded
    assert ruled.told('git status') == 'allow' and ruled.log() == []
    code, out = ruled.command('apply', agent=BARE)
    assert code == 1 and 'no permission adapter' in out['message']
    assert ruled.command('show', agent=BARE)[1]['status'] == 'not_covered'


# C-05: a set that is not one --------------------------------------------------------------------------------------

@pytest.mark.parametrize('change, why', [
    ({'schema': 'sawe.permissions@2'}, 'schema'), ({'schema': DROP}, 'schema'), ({'other': 'allow'}, 'other'), ({'other': DROP}, 'other'),
    ({'hours': 9}, 'hours'), ({'hours': 0}, 'hours'), ({'hours': True}, 'hours'), ({'hours': 1.5}, 'hours'), ({'allow': ['x']}, 'unknown fields: allow'),
    ({'groups': 'inspect'}, 'groups'), ({'groups': ['nothing']}, 'unknown groups: nothing'), ({'groups': ['commit']}, f'{AGY} has no group commit'),
    ({'read': [7]}, 'read'), ({'write': ['']}, 'write'), ({'write': ['../x']}, 'without ..'), ({'read': ['~root/x']}, 'a path'),
    ({'run': ['git status']}, 'run'), ({'run': [[]]}, 'run'), ({'must': 'git status'}, 'must')])
def test_C05_an_invalid_set_is_an_error_before_anything(ruled, change, why):
    ruled.gives({k: v for k, v in {**SET, **change}.items() if v is not DROP})
    ruled.grants(scoped_grant(allowed_agents=[AGY]))
    code, out = ruled.dispatch(*ruled.argv())
    assert code == 1 and why in out['message'] and ruled.started == [], out
    assert ruled.command('show')[0] == 1


@pytest.mark.parametrize('name', ['other', '', None, 7, ['review']], ids=repr)
def test_C05_a_purpose_that_names_no_set_is_an_error(ruled, name):
    ruled.gives(SET, name)
    assert ruled.dispatch(*ruled.argv())[0] == 1 and ruled.started == []


# C-06 and C-07: applied, or not dispatched ------------------------------------------------------------------------

@needs_opa
@pytest.mark.parametrize('broken', ['absent', 'other journal', 'other file', 'link', 'must'])
def test_C06_a_worktree_without_the_set_is_not_dispatched_to(ruled, broken):
    ruled.exact()
    if broken != 'absent':
        ruled.applied()
    if broken == 'other journal':
        ruled.hooks.write_text(json.dumps(permissions._document(ruled.path / 'another')))
    elif broken == 'other file':
        ruled.hooks.write_text(json.dumps({**json.loads(ruled.hooks.read_text()), 'more': {}}))
    elif broken == 'link':
        ruled.hooks.rename(ruled.path / 'moved')
        ruled.hooks.symlink_to(ruled.path / 'moved')
    elif broken == 'must':
        given = {**SET, 'must': ['git push']}
        ruled.gives(given)
        ruled.exact(permissions={'name': 'review', 'sha256': parameters_digest(given)})
    assert denied(ruled, *ruled.argv(), reason='PERMISSIONS_NOT_APPLIED')['reasons'] == ['PERMISSIONS_NOT_APPLIED']
    assert ruled.started == []
    code, out = ruled.command('check')
    assert code == 2 and out['status'] == 'refused' and out['reasons']


@needs_opa
def test_C06_what_was_not_seen_is_not_blamed(ruled):
    """The lesson of #109: a worktree nobody could look at is not one without its set, and nothing starts in it either."""
    ruled.exact()
    ruled.trees = [worktree('elsewhere')]
    code, out = ruled.dispatch(*ruled.argv(live=False))
    assert (code, out['status']) == (0, 'observed')
    code, out = ruled.dispatch(*ruled.argv())
    assert code == 1 and 'worktree not identified' in out['message'] and ruled.started == []
    ruled.pull.state = 'CLOSED'
    assert 'PERMISSIONS_NOT_APPLIED' not in ruled.dispatch(*ruled.argv())[1]['reasons']


@needs_opa
def test_C06_the_fact_is_of_every_dispatch_and_true_without_a_set(ruled):
    assert all('permissions_applied' in facts for facts in adapter.FACTS.values())
    ruled.gives(SET)
    operations = json.loads((ruled.path / 'profiles/p.json').read_text())['config']['operations']
    del operations['purposes']['technical_review']['permissions']
    ruled.with_config(operations=operations)
    ruled.authorize(asked=material(worktree=ruled.selector, agent=AGY))
    submitted(ruled, *ruled.argv())


@needs_opa
def test_C07_it_is_verified_again_right_before_the_start(ruled, monkeypatch):
    ruled.exact()
    ruled.applied()
    checked = PurposedDispatch._recheck

    def vanishing(self, *args):
        ruled.hooks.unlink()
        return checked(self, *args)
    monkeypatch.setattr(PurposedDispatch, '_recheck', vanishing)
    code, out = ruled.dispatch(*ruled.argv())
    assert code == 1 and 'permissions not applied' in out['message'] and ruled.started == []
    assert ruled.journal.by_key(PurposedKey.of(ruled))['state'] == 'not_committed'


@needs_opa
def test_C07_a_policy_of_1_0_0_starts_nothing_without_the_set_either(ruled):
    policy = ruled.path / 'domains/d/guard.rego'
    old = '\n'.join(x for x in (FIXTURE / 'policies/guard.rego').read_text().splitlines() if 'permissions_applied' not in x)
    policy.write_text(old)
    ruled.exact()
    code, out = ruled.dispatch(*ruled.argv())
    assert code == 1 and 'permissions not applied' in out['message'] and ruled.started == []


# C-08 and C-09: the commands --------------------------------------------------------------------------------------

def state_of(ruled):
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(ruled.path.rglob('*')) if p.is_file()}


@needs_opa
def test_C08_only_apply_and_remove_write(ruled):
    ruled.exact()
    before = state_of(ruled)
    code, out = ruled.command('show')
    assert out.pop('task_text')  # since #118: ``test_before_dispatch`` says what it has
    assert (code, out) == (0, {'status': 'shown', 'permissions': {'ref': REF, 'set': SET},
                               'told': permissions.described({'ref': REF, 'set': SET})})
    assert ruled.command('check')[0] == 2
    assert ruled.command('log') == (0, {'requests': [], 'unread': []})
    assert ruled.dispatch(*ruled.argv())[0] == ruled.dispatch(*ruled.argv(live=False))[0] == 2
    assert state_of(ruled) == before
    ruled.applied()
    assert ruled.command('check') == (0, {'status': 'applied', 'permissions': REF})
    code, out = ruled.command('remove')
    assert (code, out['status']) == (0, 'removed') and not ruled.hooks.exists()
    assert ruled.command('remove')[1]['status'] == 'absent'


@needs_opa
def test_C08_the_log_tells_what_was_asked_and_refused(ruled):
    ruled.working()
    ruled.ask('git status')
    ruled.ask('git push')
    every, = [ruled.command('log')[1]['requests']]
    assert [x['answer'] for x in every] == ['auto_approve', 'deny']
    assert ruled.command('log', '--refused')[1]['requests'] == every[1:]
    assert ruled.command('log', '--operation', every[0]['operation'])[1]['requests'] == every
    assert ruled.command('log', '--operation', 'op_x')[1]['requests'] == []


@pytest.mark.parametrize('extra', [['--profile', 'q'], ['--profile=q'], ['--'], ['--config-dir', 'x'], ['--state-dir=x'], ['--authorization', 'x'], ['--work', 'x'], ['--help']])
def test_C08_the_host_fixes_what_is_not_of_the_command_line(ruled, extra):
    code, out = ruled.command('check', *extra)
    assert (code, out['type']) == (1, 'Refused')


def refused_apply(ruled, why):
    before = ruled.hooks.read_bytes() if os.path.lexists(ruled.hooks) else None
    code, out = ruled.command('apply')
    assert code == 1 and why in out['message'], out
    assert (ruled.hooks.read_bytes() if os.path.lexists(ruled.hooks) else None) == before


@pytest.mark.parametrize('text', ['{}', 'not json', '{"other": {}}', json.dumps({permissions.MARK: {}, 'other': {}}), '[]'])
def test_C09_a_file_that_is_not_of_sawe_is_left_alone(ruled, text):
    ruled.hooks.parent.mkdir()
    ruled.hooks.write_text(text)
    refused_apply(ruled, 'not of SAWE')
    code, out = ruled.command('remove')
    assert code == 1 and 'not of SAWE' in out['message'] and ruled.hooks.read_text() == text


@pytest.mark.parametrize('what', ['file', 'directory'])
def test_C09_nothing_is_written_through_a_link(ruled, what):
    other = ruled.path / 'other'
    other.mkdir()
    if what == 'directory':
        (ruled.tree / '.agents').symlink_to(other)
    else:
        ruled.hooks.parent.mkdir()
        ruled.hooks.symlink_to(other / 'hooks.json')
    code, out = ruled.command('apply')
    assert code == 1 and 'not of SAWE' in out['message'] and list(other.iterdir()) == []


def test_C09_a_versioned_file_is_refused(ruled):
    ruled.applied()
    subprocess.run(['git', '-C', str(ruled.tree), 'add', '-f', '.agents/hooks.json'], check=True)
    refused_apply(ruled, 'versioned')
    ruled.hooks.unlink()
    refused_apply(ruled, 'versioned')


def test_C09_the_file_is_out_of_git_status_and_excluded_once(ruled):
    ruled.applied()
    ruled.applied()
    assert subprocess.run(['git', '-C', str(ruled.tree), 'status', '--porcelain'], capture_output=True, text=True, check=True).stdout == ''
    assert (ruled.tree / '.git/info/exclude').read_text().splitlines().count('/.agents/hooks.json') == 1


def test_C09_a_set_that_refuses_what_it_must_allow_is_not_applied(ruled):
    ruled.gives({**SET, 'must': ['git status', 'python3 ~/validate.py review.md']})
    refused_apply(ruled, 'python3 ~/validate.py review.md')
    assert not ruled.hooks.exists()


@pytest.mark.parametrize('program', ['/nothing/python', '/bin/true', '/bin/echo'])
def test_C09_a_hook_that_does_not_answer_is_not_left(ruled, monkeypatch, program):
    monkeypatch.setattr(permissions.sys, 'executable', program)
    refused_apply(ruled, 'does not answer')
    assert not ruled.hooks.exists()


@pytest.mark.parametrize('there', [True, False], ids=['an exclude file', 'none'])
@pytest.mark.parametrize('fails', ['test', 'write'])
def test_C09_an_apply_that_fails_leaves_nothing_behind(ruled, monkeypatch, there, fails):
    exclude = ruled.tree / '.git/info/exclude'
    if not there:
        exclude.unlink(missing_ok=True)
    before = exclude.read_bytes() if there else None

    def broken(*_):
        raise OSError('no space left')
    monkeypatch.setattr(permissions, '_tested' if fails == 'test' else '_document', broken)
    code, out = ruled.command('apply')
    assert code == 1 and 'no space left' in out['message']
    assert not (ruled.tree / '.agents').exists() and (exclude.read_bytes() if exclude.exists() else None) == before


def test_C09_an_applied_set_survives_an_apply_that_fails(ruled, monkeypatch):
    ruled.applied()
    monkeypatch.setattr(permissions.sys, 'executable', '/bin/true')
    refused_apply(ruled, 'does not answer')
    assert ruled.hooks.exists()


def test_C09_a_journal_that_cannot_be_read_is_told(ruled):
    (ruled.state / 'journal.db').write_text('not a journal')
    refused_apply(ruled, 'journal cannot be read')


# C-10: what is recorded -------------------------------------------------------------------------------------------

@needs_opa
def test_C10_the_log_is_private_and_has_no_content_of_a_file(ruled):
    ruled.working()
    assert ruled.log() == []  # what apply asked to test the hook is no request
    ruled.ask(tool='write_file', Path='review.md', Content='SECRET')
    ruled.ask("cat > review.md <<'EOF'\nSECRET\nEOF")
    ruled.ask('git log ' + 'x' * 1000)
    ruled.ask('curl ' + 'y' * 1000)
    path = ruled.state / permissions.LOG
    assert stat.S_IMODE(path.stat().st_mode) == 0o600 and ruled.tree not in path.parents
    lines = ruled.log()
    assert 'SECRET' not in path.read_text() and [x['asked'] for x in lines[:2]] == ['review.md', 'cat > review.md << ...']
    assert all(len(x['asked']) <= 300 and len(x.get('why', '')) <= 300 for x in lines) and lines[3]['why'].startswith('SAWE: ')
    assert set(lines[0]) == {'at', 'operation', 'set', 'tool', 'asked', 'answer'} and lines[0]['set'] == REF


# C-11, C-12 and the table of §6.3: the hook -----------------------------------------------------------------------

@needs_opa
def test_the_hook_answers_as_the_table_says(ruled):
    assert ruled.told('git status') == 'allow'  # no operation
    dispatch = ruled.working()
    created = ruled.record(dispatch)['created_at']
    assert ruled.ask('git status') == {'decision': 'auto_approve'}
    refused = ruled.ask('git push origin x')
    assert refused['decision'] == 'deny' and refused['reason'].startswith('SAWE: git push')
    assert ruled.told('git status', now=created + 2 * 3600 - 1) == 'auto_approve'
    assert ruled.told('git status', now=created + 2 * 3600) == ruled.told('git push', now=created + 2 * 3600) == 'allow'
    assert ruled.told(paths=['/another/tree']) == 'allow'
    assert ruled.told(paths=['/another/tree', str(ruled.tree)]) == 'auto_approve'  # another folder takes nothing from it
    assert ruled.told('cat x', paths=[str(ruled.tree)]) == 'auto_approve'
    ruled.ends(dispatch)
    assert ruled.told('git status') == ruled.told('git push') == 'allow'


@needs_opa
def test_the_rest_is_asked_when_the_set_says_so(ruled):
    given = {**SET, 'other': 'ask'}
    ruled.gives(given)
    ruled.applied()
    ruled.exact(permissions={'name': 'review', 'sha256': parameters_digest(given)})
    submitted(ruled, *ruled.argv())
    assert (ruled.told('git status'), ruled.told('git push')) == ('auto_approve', 'ask')


@needs_opa
def test_the_plans_of_agy_are_its_own_to_write(ruled):
    ruled.working()
    own = ruled.path / 'brain'

    def told(directory):
        return hook.answer(ruled.state, {'toolCall': {'name': 'write_file', 'args': {'Path': str(own / 'plan.md')}},
                                         'workspacePaths': [str(ruled.tree)], 'artifactDirectoryPath': directory}, time.time())['decision']
    assert [told(str(own)), told(None), told(str(ruled.path)), told('brain')] == ['auto_approve', 'deny', 'deny', 'deny']
    own = ruled.tree / 'src'
    assert told(str(own)) == told(str(ruled.tree)) == 'deny'  # a folder of the worktree is not agy's own


def rows(tmp_path, count, **change):
    row = {'operation_id': 'op_1', 'state': 'submitted', 'created_at': 0.0, 'expectation': json.dumps(
        {'execution': {'worktree': f'repo::{tmp_path}', 'task': 'task_1'}, 'permissions': {'ref': REF, 'set': SET}})}
    return type('J', (), {'pending': lambda self: [{**row, **change}] * count})()


@pytest.mark.parametrize('count, change, why', [
    (0, {}, '0 operations'), (1, {}, ''), (2, {}, '2 operations'), (1, {'state': 'intended'}, ''), (1, {'state': 'uncertain'}, '0 operations'),
    (1, {'expectation': None}, '0 operations'), (1, {'created_at': -7200.0}, 'the permission set expired')])
def test_the_hook_answers_for_one_open_operation_alone(tmp_path, count, change, why):
    given, told = hook.standing(rows(tmp_path, count, **change), [str(tmp_path)], 1.0)
    assert (given is not None) == (why == '') and told.startswith(why)


def test_the_hook_does_not_answer_with_the_set_of_another_agent(tmp_path):
    """An operation of OpenCode has its rules in a file: a session of agy in that worktree takes nothing from it."""
    for agent, good in ((AGY, True), ('opencode', False)):
        expected = {'execution': {'worktree': f'repo::{tmp_path}', 'task': 'task_1', 'runtime': {'requested': agent}}, 'permissions': {'ref': REF, 'set': SET}}
        given, why = hook.standing(rows(tmp_path, 1, expectation=json.dumps(expected)), [str(tmp_path)], 1.0)
        assert (given is not None) == good and (good or why == 'the permission set is of another agent')


@needs_opa
def test_two_operations_in_one_worktree_have_no_answer(ruled):
    dispatch = ruled.working()
    record = ruled.record(dispatch)
    other = Journal(ruled.state / 'journal.db').reserve(
        operation_key='k', capability='dispatch_reviewer', target='o/r#2', parameters={}, expectation=json.loads(record['expectation']))
    assert other and ruled.told('git status') == ruled.told('git push') == 'allow'


@needs_opa
@pytest.mark.parametrize('journal', ['absent', 'unreadable'])
def test_a_journal_that_says_nothing_leaves_agy_to_itself(ruled, journal):
    ruled.working()
    path = ruled.state / 'journal.db'
    for file in ruled.state.glob('journal.db*'):
        file.unlink()
    if journal == 'unreadable':
        path.write_text('not a journal')
    assert ruled.told('git push') == 'allow' and path.exists() == (journal == 'unreadable')


@needs_opa
def test_C11_the_hook_changes_nothing_of_the_journal(ruled):
    dispatch = ruled.working()
    path = ruled.state / 'journal.db'
    before, record, events = path.read_bytes(), ruled.record(dispatch), ruled.journal.events(ruled.record(dispatch)['operation_id'])
    path.chmod(0o400)
    ruled.ask('git status')
    ruled.ask('git push')
    path.chmod(0o600)
    assert path.read_bytes() == before
    assert ruled.record(dispatch) == record and ruled.journal.events(record['operation_id']) == events


BAD = ['not json', '', '[]', '{}', '{"toolCall": {}}', '{"toolCall": {"name": "x"}, "workspacePaths": []}', '{"toolCall": {"name": "x"}, "workspacePaths": "/x"}',
       '{"toolCall": {"name": 7}, "workspacePaths": ["/x"]}', '{"toolCall": {"name": "x", "args": [1]}, "workspacePaths": ["/x"]}', '{"toolCall": {"name": "x"}}']


@pytest.mark.parametrize('text', BAD)
def test_C12_what_is_no_request_is_asked_and_never_let_go(ruled, monkeypatch, text, capsys):
    import io
    monkeypatch.setattr(hook.sys, 'argv', ['hook', str(ruled.state)])
    monkeypatch.setattr(hook.sys, 'stdin', io.StringIO(text))
    hook.main()
    assert json.loads(capsys.readouterr().out)['decision'] == 'force_ask'


@needs_opa
def test_C12_an_error_of_its_own_is_asked(ruled, monkeypatch):
    import io
    ruled.working()
    asked = {'toolCall': {'name': 'run_command', 'args': {'CommandLine': 'git status'}}, 'workspacePaths': [str(ruled.tree)]}
    monkeypatch.setattr(hook, 'decide', lambda *_: 1 / 0)
    monkeypatch.setattr(hook.sys, 'argv', ['hook', str(ruled.state)])
    monkeypatch.setattr(hook.sys, 'stdin', io.StringIO(json.dumps(asked)))
    hook.main()
    assert json.loads(ruled.capsys.readouterr().out) == {'decision': 'force_ask', 'reason': 'SAWE could not decide: ZeroDivisionError'}


@needs_opa
def test_the_command_in_the_worktree_answers_as_a_process(ruled):
    ruled.working()
    entry, = json.loads(ruled.hooks.read_text())[permissions.MARK]['PreToolUse']
    assert entry['matcher'] == '*' and str(ruled.tree) not in entry['hooks'][0]['command']
    (ruled.tree / 'json.py').write_text('raise SystemExit("planted")')  # python -I: nothing of the worktree is imported
    for line, told in (('git status', 'auto_approve'), ('git push', 'deny')):
        asked = {'toolCall': {'name': 'run_command', 'args': {'CommandLine': line}}, 'workspacePaths': [str(ruled.tree)]}
        done = subprocess.run(entry['hooks'][0]['command'], shell=True, input=json.dumps(asked), capture_output=True, text=True, cwd=ruled.tree, timeout=30)
        assert done.returncode == 0 and json.loads(done.stdout)['decision'] == told, done


def test_every_host_command_is_there():
    assert set(dispatch_pilot.PERMISSIONS) == {'show', 'apply', 'check', 'log', 'remove'}
