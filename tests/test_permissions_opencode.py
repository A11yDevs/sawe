"""The developer on OpenCode (#108, PR D of 1.1.0): D-01 to D-06 of docs/specs/1.1.0/especificacao.md.

The set in the authorization, in the operation and in the worktree; ``worker permissions``; and what outlives the
operation. What the rules allow is in ``test_permission_rules``. OpenCode, Orca and GitHub are simulated: no test calls
``opencode``, and no worker is launched.
"""
import hashlib
import json
import os
import subprocess
import time

import pytest

from orca_fixtures import worktree
from sawe.authorization import parameters_digest
from sawe.journal import Journal
from sawe_orca import permissions
from sawe_orca.adapter import PurposedDispatch
from sawe_orca.dispatch_pilot import permissions_main, pilot_runtime
from sawe_orca.opencode import OpenCode
from sawe_orca.permissions import rules
from sawe_orca.transcript import RuntimeEvidenceError
from test_dispatch_contracts_and_pilot import ISSUE, ISSUE_TARGET, REPO, argv, material
from test_documents import needs_opa
from test_grants import desk, unflushed  # noqa: F401 - fixtures of the command that writes an authorization
from test_managed import OPERATIONS
from test_v080_frente_a import Scoped, denied, submitted

SET = {'schema': permissions.SCHEMA, 'other': 'deny', 'hours': 2, 'groups': ['inspect', 'test', 'deliver', 'commit', 'publish'], 'read': [], 'write': ['.'],
       'run': [], 'must': ['git push origin HEAD', 'gh pr create --base develop --title "x" --body-file .scratch/b.md', 'gh pr comment 1 --body-file .scratch/r.md']}
WITH_BASE = {**SET, 'base': ['develop']}
REF = {'name': 'code', 'sha256': parameters_digest(WITH_BASE)}
BUILT_IN = [{'action': '*', 'resource': '*', 'effect': 'allow'}]


class Shop(Scoped):
    """A yard whose implementation has a permission set, with a worktree on a branch of its own."""

    def __init__(self, path, capsys):
        super().__init__(path, capsys)
        self.tree, self.state = path / 'tree', path / 'state'
        subprocess.run(['git', 'init', '-q', '-b', 'feat/x', str(self.tree)], check=True)
        self.trees = [worktree(path=str(self.tree))]
        self.file = self.tree / '.opencode/opencode.json'
        self.selector = f'id:repo::{self.tree}'
        self.serves = 'developer'
        self.reads = lambda found: found  # what OpenCode makes of the rules of the file
        self.asked_opencode = []
        self.journal
        self.gives(SET)

    def gives(self, given, bases=('develop',), **purposes):
        operations = json.loads(json.dumps(OPERATIONS))
        operations['permission_sets'] = {'code': given}
        for name in ('implementation', 'technical_review'):
            operations['purposes'][name]['permissions'] = 'code'
        operations['contracts'] = ['technical_review']
        self.with_config(operations=operations, integration_branches=list(bases) if bases is not None else None)

    def opencode(self, args, directory):
        self.asked_opencode.append((tuple(args), directory))
        assert args[1:] == ['debug', 'agents'] and directory == str(self.tree)
        found = json.loads(self.file.read_text())['agents'] if self.file.exists() else {}
        return json.dumps([{'id': 'build', 'permissions': BUILT_IN}, *(
            {'id': k, 'permissions': self.reads([*BUILT_IN, *v['permissions']])} for k, v in found.items())])

    def command(self, *args, agent='opencode', purpose='implementation', runtimes=None):
        asked = {'show': ['--purpose', purpose], 'remove': ['--worktree', self.selector]}.get(args[0], ['--purpose', purpose, '--worktree', self.selector])
        found = {'opencode': OpenCode(runner=self.opencode)} if runtimes is None else runtimes
        code = permissions_main([*args, *asked, '--agent', agent], config_dir=self.path, state_dir=self.state, profile='p', repository=REPO,
                                runtime=pilot_runtime(REPO, **self.transports(), validator=self.validate, runtimes=found))
        return code, json.loads(self.capsys.readouterr().out)

    def applied(self):
        code, out = self.command('apply')
        assert code == 0 and out == {'status': 'applied', 'file': str(self.file), 'permissions': REF}, out

    def argv(self, **kwargs):
        return argv('implementation', ISSUE_TARGET, head=None, **{'--worktree': self.selector}, **kwargs)

    def exact(self, **change):
        self.authorize('dispatch_developer', ISSUE_TARGET, material('implementation', kind='issue', number=ISSUE, worktree=self.selector, **{
            'permissions': REF, **change}))

    def working(self):
        self.exact()
        self.applied()
        return submitted(self, *self.argv())

    def files(self):
        """All but what SQLite keeps by a journal that is only read."""
        return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(self.path.rglob('*'))
                if p.is_file() and not p.name.endswith(('-shm', '-wal'))}


@pytest.fixture(autouse=True)
def waited(monkeypatch):
    found = []
    monkeypatch.setattr(permissions.in_use, '__kwdefaults__', {**permissions.in_use.__kwdefaults__, 'wait': found.append})
    return found


@pytest.fixture
def shop(tmp_path, capsys):
    return Shop(tmp_path, capsys)


@pytest.fixture
def yard(shop):
    """What the fixture ``desk`` of the command that authorizes is about, here."""
    return shop


# D-01: the file ---------------------------------------------------------------------------------------------------

def test_D01_the_file_has_the_rules_of_the_set_for_the_profile_of_the_purpose(shop):
    shop.applied()
    told = json.loads(shop.file.read_text())
    assert told['default_agent'] == 'developer' and told['agents']['developer']['mode'] == 'primary'
    assert told['agents']['developer']['permissions'] == rules.rules(WITH_BASE, shop.tree)
    assert subprocess.run(['git', '-C', str(shop.tree), 'status', '--porcelain'], capture_output=True, text=True, check=True).stdout == ''
    assert shop.command('check') == (0, {'status': 'applied', 'permissions': REF})


def test_D01_the_set_that_is_authorized_has_the_base_of_the_profile(shop):
    code, out = shop.command('show')
    assert code == 0 and out['permissions'] == {'ref': REF, 'set': WITH_BASE, 'profile': 'developer'}
    assert '  base:     "develop"' in out['told']
    shop.gives(SET, bases=['next'])
    assert shop.command('show')[1]['permissions']['ref']['sha256'] != REF['sha256']
    shop.gives({**SET, 'groups': ['inspect']})  # which opens no PR: the digest is that of the set alone
    assert shop.command('show')[1]['permissions']['ref']['sha256'] == parameters_digest({**SET, 'groups': ['inspect']})


@pytest.mark.parametrize('bases', [None, [], [''], ['*'], [7]], ids=repr)
def test_D02_to_publish_the_profile_has_to_name_the_base(shop, bases):
    shop.gives(SET, bases=bases)
    code, out = shop.dispatch(*shop.argv())
    assert code == 1 and 'invalid permission set code' in out['message'] and shop.started == []


@pytest.mark.parametrize('change', [{'write': ['src/*']}, {'run': [['ls', '*']]}, {'base': ['main']}], ids=['path', 'command', 'base'])
def test_a_set_that_the_rules_cannot_say_is_an_error_before_anything(shop, change):
    shop.gives({**SET, **change})
    assert shop.dispatch(*shop.argv())[0] == shop.command('show')[0] == shop.command('apply')[0] == 1
    assert shop.started == [] and not shop.file.exists()


# The dispatch -----------------------------------------------------------------------------------------------------

@needs_opa
def test_one_authorization_dispatches_the_developer_with_its_set(shop):
    dispatch = shop.working()
    assert shop.expected(dispatch)['permissions'] == {'ref': REF, 'set': WITH_BASE, 'profile': 'developer'}


@needs_opa
def test_an_authorization_of_another_set_or_of_none_dispatches_nothing(shop):
    shop.applied()
    shop.exact(permissions={**REF, 'sha256': parameters_digest(SET)})  # without the base
    denied(shop, *shop.argv())
    shop.authorize('dispatch_developer', ISSUE_TARGET, material('implementation', kind='issue', number=ISSUE, worktree=shop.selector))
    denied(shop, *shop.argv())
    assert shop.started == []


@needs_opa
@pytest.mark.parametrize('broken', ['absent', 'a rule more', 'a rule less', 'link', 'must', 'branch', 'detached', 'base'])
def test_a_worktree_without_the_rules_is_not_dispatched_to(shop, broken):
    shop.exact()
    if broken != 'absent':
        shop.applied()
    if broken in ('a rule more', 'a rule less'):
        told = json.loads(shop.file.read_text())
        given = told['agents']['developer']['permissions']
        given.append(BUILT_IN[0]) if broken == 'a rule more' else given.pop()
        shop.file.write_text(json.dumps(told))
    elif broken == 'link':
        shop.file.rename(shop.path / 'moved')
        shop.file.symlink_to(shop.path / 'moved')
    elif broken == 'must':
        given = {**SET, 'must': ['git push --force']}
        shop.gives(given)
        shop.exact(permissions={'name': 'code', 'sha256': parameters_digest({**given, 'base': ['develop']})})
    elif broken == 'branch':
        subprocess.run(['git', '-C', str(shop.tree), 'symbolic-ref', 'HEAD', 'refs/heads/develop'], check=True)
    elif broken == 'detached':
        (shop.tree / '.git/HEAD').write_text('0' * 40 + '\n')
    elif broken == 'base':
        shop.gives(SET, bases=['next', 'develop'])
        shop.exact(permissions={'name': 'code', 'sha256': parameters_digest({**SET, 'base': ['develop', 'next']})})
    assert denied(shop, *shop.argv(), reason='PERMISSIONS_NOT_APPLIED')['reasons'] == ['PERMISSIONS_NOT_APPLIED']
    code, out = shop.command('check')
    assert code == 2 and out['reasons'] and shop.started == []


@needs_opa
def test_it_is_verified_again_right_before_the_start(shop, monkeypatch):
    shop.exact()
    shop.applied()
    checked = PurposedDispatch._recheck

    def vanishing(self, *args):
        shop.file.unlink()
        return checked(self, *args)
    monkeypatch.setattr(PurposedDispatch, '_recheck', vanishing)
    code, out = shop.dispatch(*shop.argv())
    assert code == 1 and 'permissions not applied' in out['message'] and shop.started == []


# D-03: the branch -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('branch, good', [('main', False), ('master', False), ('develop', False), ('Develop', False), ('next', False), ('feat/main', True)])
def test_D03_nothing_is_published_from_a_branch_that_nothing_is_pushed_to(shop, branch, good):
    shop.gives({**SET, 'must': []}, bases=['next'])
    subprocess.run(['git', '-C', str(shop.tree), 'symbolic-ref', 'HEAD', f'refs/heads/{branch}'], check=True)
    code, out = shop.command('apply')
    assert (code == 0) == good == shop.file.exists() and (good or f'on {branch}' in out['message'])
    shop.gives({**SET, 'groups': ['inspect', 'commit'], 'must': []})
    assert shop.command('apply')[0] == 0  # what pushes nothing may be anywhere


# D-04: applied, and in use ----------------------------------------------------------------------------------------

def unchanged(shop, why):
    before = shop.files()
    code, out = shop.command('apply')
    assert code == 1 and why in out['message'], out
    assert shop.files() == before


@pytest.mark.parametrize('text', ['{}', 'not json', '[]', '{"agents": {"developer": {}}}', '{"$schema": "https://opencode.ai/config.json"}'])
def test_D04_a_file_that_is_not_of_sawe_is_left_alone(shop, text):
    shop.file.parent.mkdir()
    shop.file.write_text(text)
    unchanged(shop, 'not of SAWE')
    code, out = shop.command('remove')
    assert code == 1 and 'not of SAWE' in out['message'] and shop.file.read_text() == text


def test_D04_a_versioned_file_is_refused(shop):
    shop.applied()
    subprocess.run(['git', '-C', str(shop.tree), 'add', '-f', '.opencode/opencode.json'], check=True)
    unchanged(shop, 'versioned')


@pytest.mark.parametrize('what', ['file', 'directory'])
def test_D04_nothing_is_written_through_a_link(shop, what):
    other = shop.path / 'other'
    other.mkdir()
    if what == 'directory':
        (shop.tree / '.opencode').symlink_to(other)
    else:
        shop.file.parent.mkdir()
        shop.file.symlink_to(other / 'opencode.json')
    assert shop.command('apply')[0] == 1 and list(other.iterdir()) == []


def test_D04_a_set_that_refuses_what_it_must_allow_is_not_applied(shop):
    shop.gives({**SET, 'must': ['git status', 'git push origin HEAD:main']})
    unchanged(shop, 'git push origin HEAD:main')
    assert shop.asked_opencode == []


def silent(*_):
    raise RuntimeEvidenceError('opencode unavailable: FileNotFoundError')


@pytest.mark.parametrize('reads, why', [
    (lambda found: BUILT_IN, 'does not show'), (lambda found: found[:-1], 'does not show'), (lambda found: [*found, *BUILT_IN], 'does not show'),
    (silent, 'opencode unavailable')], ids=['not read yet', 'one less', 'something opens it after', 'no opencode'])
def test_D04_rules_that_opencode_does_not_use_are_not_left(shop, waited, reads, why):
    shop.reads = reads
    exclude = shop.tree / '.git/info/exclude'
    before = exclude.read_bytes()
    unchanged(shop, why)
    assert not shop.file.parent.exists() and exclude.read_bytes() == before
    assert len(shop.asked_opencode) == 10 and waited == [2] * 9


def test_D04_an_applied_set_survives_an_apply_that_fails(shop):
    shop.applied()
    shop.reads = lambda found: BUILT_IN
    shop.gives({**SET, 'write': ['src']})
    unchanged(shop, 'does not show')


def test_D04_the_service_may_take_a_while_to_read_the_file(shop, waited):
    shop.reads = lambda found: found if len(shop.asked_opencode) > 3 else BUILT_IN
    shop.applied()
    assert waited == [2] * 3


def test_D04_without_a_reader_of_opencode_nothing_is_applied(shop):
    code, out = shop.command('apply', runtimes={})
    assert code == 1 and 'nothing here reads' in out['message'] and not shop.file.exists()


def test_D04_check_asks_opencode_and_a_dispatch_does_not(shop):
    shop.applied()
    shop.reads = lambda found: [*found, *BUILT_IN]
    code, out = shop.command('check')
    assert code == 2 and 'does not show' in out['reasons'][0]
    shop.asked_opencode.clear()
    shop.exact()
    shop.dispatch(*shop.argv(live=False))
    assert shop.asked_opencode == []


# D-05: nothing ends by itself -------------------------------------------------------------------------------------

@needs_opa
def test_D05_check_tells_when_the_operation_ended_and_the_file_stayed(shop):
    dispatch = shop.working()
    assert 'warnings' not in shop.command('check')[1]
    shop.ends(dispatch)
    operation = shop.record(dispatch)['operation_id']
    code, out = shop.command('check')
    assert (code, out['status']) == (0, 'applied') and operation in out['warnings'][0] and 'remove' in out['warnings'][0]
    shop.gives({**SET, 'write': ['src']})  # also when it is no longer the set of the profile
    code, out = shop.command('check')
    assert code == 2 and operation in out['warnings'][0]
    shop.gives(SET)
    assert shop.command('remove')[1]['status'] == 'removed' and not shop.file.exists()
    code, out = shop.command('check')
    assert code == 2 and 'warnings' not in out


@needs_opa
def test_D05_a_set_applied_again_is_for_what_comes_next(shop):
    shop.ends(shop.working())
    shop.applied()
    later = time.time() + 5
    os.utime(shop.file, (later, later))
    assert 'warnings' not in shop.command('check')[1]


@needs_opa
def test_D05_the_hours_are_told_and_end_nothing(shop):
    dispatch = shop.working()
    created = shop.record(dispatch)['created_at']
    assert permissions.left_behind(shop.tree, shop.state, created + 2 * 3600 - 1) is None
    assert 'the 2 h' in permissions.left_behind(shop.tree, shop.state, created + 2 * 3600)
    assert shop.file.exists()


@needs_opa
def test_D05_a_worker_that_may_still_run_did_not_end(shop):
    dispatch = shop.working()
    Journal(shop.state / 'journal.db').mark(shop.record(dispatch)['operation_id'], 'uncertain')
    assert 'warnings' not in shop.command('check')[1]


def test_D05_a_journal_that_cannot_be_read_is_told(shop):
    shop.applied()
    (shop.state / 'journal.db').write_text('not a journal')
    assert 'journal cannot be read' in shop.command('check')[1]['warnings'][0]


def test_D05_the_screens_say_that_the_rules_do_not_end(shop, desk):  # noqa: F811
    assert 'do not end by themselves after 2 h' in shop.command('show')[1]['told'][-1]
    code, out, shown = desk()  # the reviewer on OpenCode has a set too
    assert code == 0 and out['permissions'] == REF and 'do not end by themselves after 2 h' in shown and 'h from the dispatch' not in shown
    assert permissions.described({'ref': REF, 'set': SET}, permissions.AGY)[-1].endswith('2 h from the dispatch')


# The commands -----------------------------------------------------------------------------------------------------

@needs_opa
def test_only_apply_and_remove_write(shop):
    shop.exact()
    before = shop.files()
    shop.command('show')
    shop.command('check')
    shop.dispatch(*shop.argv())
    assert shop.files() == before and shop.started == []


def test_agy_has_no_group_to_commit_or_publish(shop):
    code, out = shop.command('show', agent='antigravity')
    assert code == 1 and 'antigravity has no group commit, publish' in out['message']
    assert set(permissions.ADAPTERS) == {'antigravity', 'opencode'}
