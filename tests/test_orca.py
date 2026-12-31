import json, os, subprocess, sys
import pytest
from sawe_orca.orca import Orca, OrcaError, OrcaScope, OrcaUnreachable
from orca_fixtures import workers_answer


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
    for key in CALLER:  # the ones of a terminal of Orca, if the tests are run in one
        monkeypatch.delenv(key, raising=False)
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
    assert kwargs['env'] is None and kwargs['cwd'] is None and os.environ['ORCA_AGENT_SESSION_ID'] == 'sess_1'


def test_V6_a_list_of_one_run_is_still_refused():
    orca = Orca(runner=lambda args: workers_answer(args, [], scope='bound'))
    with pytest.raises(OrcaScope, match='one Run, not all'):
        orca.inventory()


# #105: the workers of every Run, from any terminal (A-01 to A-08 of the 1.1.0) -------------------

LIST = ['orca', 'orchestration', 'worker-list', '--json']
CALLER = ('ORCA_AGENT_SESSION_ID', 'ORCA_AGENT_SESSION_SPAWN_TOKEN', 'ORCA_TERMINAL_HANDLE', 'ORCA_PANE_KEY', 'ORCA_TAB_ID',
          'ORCA_WORKTREE_ID', 'ORCA_WORKSPACE_ID', 'ORCA_CLI_CWD')
WHICH_ORCA = ('ORCA_USER_DATA_PATH', 'ORCA_ENVIRONMENT', 'ORCA_PAIRING_CODE', 'ORCA_REMOTE_PAIRING', 'ORCA_RUNTIME_SOURCE_X',
              'ORCA_ANYTHING_ELSE')
MARK = 'ORCA_STRUCTURED_SESSION'


class Reads:
    """``subprocess.run`` answering ``worker-list`` with one scope, or one failure, for each reading, in order."""

    def __init__(self, *scopes, workers=()):
        self.scopes, self.workers, self.calls = list(scopes), workers, []

    def __call__(self, args, **kwargs):
        self.calls.append((args, kwargs))
        scope = self.scopes.pop(0)
        if isinstance(scope, Exception):
            raise scope
        return subprocess.CompletedProcess(args, 0, json.dumps(workers_answer(args, self.workers, scope=scope)), '')

    @property
    def marks(self):
        return [kwargs['env'].get(MARK) for _, kwargs in self.calls]


def reads(monkeypatch, *scopes, **how):
    monkeypatch.delenv(MARK, raising=False)
    found = Reads(*scopes, **how)
    monkeypatch.setattr(subprocess, 'run', found)
    return found


def test_105_only_what_says_who_is_calling_is_removed(monkeypatch):
    for name in (*CALLER, *WHICH_ORCA):
        monkeypatch.setenv(name, 'x')
    found = reads(monkeypatch, 'bound', 'all')
    Orca()._run(LIST)
    kept = {k: v for k, v in os.environ.items() if k not in CALLER}
    assert set(WHICH_ORCA) <= set(kept)
    assert [kwargs['env'] for _, kwargs in found.calls] == [kept, {**kept, MARK: '1'}]
    assert [kwargs['cwd'] for _, kwargs in found.calls] == ['/', '/']


DOWN = subprocess.TimeoutExpired('orca', 1)


@pytest.mark.parametrize('scopes, marks, refused', [
    (['all'], [None], None), (['bound', 'all'], [None, '1'], None), (['bound', 'bound'], [None, '1'], OrcaScope),
    ([None, 'bound'], [None, '1'], OrcaScope), ([DOWN], [None], OrcaUnreachable),
    (['bound', DOWN], [None, '1'], OrcaUnreachable)])
def test_105_it_asks_again_only_when_the_answer_is_not_of_all(monkeypatch, scopes, marks, refused):
    found = reads(monkeypatch, *scopes)
    if refused:
        with pytest.raises(refused) as raised:
            Orca().inventory()
        assert type(raised.value) is refused
    else:
        assert Orca().inventory().incomplete is None
    assert found.marks == marks and found.scopes == []


@pytest.mark.parametrize('scope', [{}, {'scope': None}, {'scope': 'all'}, {'scope': ['all']}],
                         ids=['absent', 'null', 'text', 'list'])
def test_105_an_answer_that_does_not_say_its_scope_is_not_of_all(monkeypatch, scope):
    def answer(args, **kwargs):
        found = workers_answer(args)
        del found['result']['scope']
        found['result'].update(scope)
        marks.append(kwargs['env'].get(MARK))
        return subprocess.CompletedProcess(args, 0, json.dumps(found), '')

    marks = []
    monkeypatch.delenv(MARK, raising=False)
    monkeypatch.setattr(subprocess, 'run', answer)
    with pytest.raises(OrcaScope):
        Orca().inventory()
    assert marks == [None, '1']


@pytest.mark.parametrize('stdout', ['not json', '[]', '{"ok": false, "error": {"code": "c"}}', '{"ok": true, "result": []}',
                                    '{"ok": false, "result": {"scope": {"source": "bound"}}}'])
def test_105_what_is_no_answer_is_not_asked_again(monkeypatch, stdout):
    ran = Ran(stdout=stdout)
    monkeypatch.setattr(subprocess, 'run', ran)
    with pytest.raises(OrcaError) as raised:
        Orca().inventory()
    assert len(ran.calls) == 1 and not isinstance(raised.value, OrcaScope)


def test_105_two_inventories_of_one_orca_do_not_change_how_the_other_is_read(monkeypatch):
    many = [{'dispatchId': f'd{i}', 'taskId': 't', 'state': 'succeeded', 'liveness': 'exited'} for i in range(250)]
    orca, asked, inner = Orca(), [], []

    def run(args, **kwargs):
        mark, later = kwargs['env'].get(MARK), '--cursor' in args
        asked.append((later, mark))
        if later and not inner:  # before the last page of the first, another whole inventory is read
            inner.append(None)
            inner.append(orca.inventory())
        bound = len(asked) == 1  # only the first reading of the first inventory is of one Run
        return subprocess.CompletedProcess(args, 0, json.dumps(workers_answer(args, many, scope='bound' if bound else 'all')), '')

    monkeypatch.delenv(MARK, raising=False)
    monkeypatch.setattr(subprocess, 'run', run)
    found = [orca.inventory(), inner[1], orca.inventory()]
    assert [(len(i.workers), i.incomplete) for i in found] == [(250, None)] * 3
    plain = [(False, None), (True, None), (True, None)]
    assert asked == [(False, None), (False, '1'), (True, '1'), *plain, (True, '1'), *plain]


def test_105_a_directory_that_is_gone_is_an_orca_that_cannot_be_run(tmp_path, monkeypatch):
    gone = tmp_path / 'gone'
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()
    with pytest.raises(OrcaUnreachable):
        Orca('bin/orca').inventory()


def test_105_the_other_pages_are_read_as_the_first(monkeypatch):
    many = [{'dispatchId': f'd{i}', 'taskId': 't', 'state': 'succeeded', 'liveness': 'exited'} for i in range(250)]
    found, orca = reads(monkeypatch, 'bound', 'all', 'all', 'all', 'all', 'all', 'all', workers=many), Orca()
    for marks in ([None, '1', '1', '1'], [None, None, None]):  # another inventory starts from the first way again
        found.calls.clear()
        inventory = orca.inventory()
        assert (len(inventory.workers), inventory.pages, inventory.incomplete) == (250, 3, None) and found.marks == marks
    assert all(kwargs['cwd'] == '/' for _, kwargs in found.calls)


def test_105_a_later_page_of_one_run_is_not_asked_again(monkeypatch):
    many = [{'dispatchId': f'd{i}', 'taskId': 't', 'state': 'succeeded', 'liveness': 'exited'} for i in range(250)]
    found = reads(monkeypatch, 'all', 'bound', workers=many)
    assert 'one Run' in Orca().inventory().incomplete and found.marks == [None, None]


@pytest.mark.parametrize('of_all', ["os.getcwd() == '/' and 'ORCA_TERMINAL_HANDLE' not in os.environ",
                                    f"os.environ.get('{MARK}') == '1'"])
def test_105_an_orca_named_by_a_relative_path_lists_all_from_inside_a_worktree(tmp_path, monkeypatch, of_all):
    """A real process: Orca is found from where it was called, and run from the root."""
    program = tmp_path / 'bin/orca'
    program.parent.mkdir()
    program.write_text(f"""#!{sys.executable}
import json, os
of_all = os.environ['ORCA_USER_DATA_PATH'] == '/one' and {of_all}
print(json.dumps({{'ok': True, 'result': {{'workers': [], 'scope': {{'source': 'all' if of_all else 'bound'}},
                  'page': {{'limit': 100, 'total': 0, 'hasMore': False, 'nextCursor': None}}}}}}))
""")
    program.chmod(0o755)
    monkeypatch.delenv(MARK, raising=False)
    monkeypatch.setenv('ORCA_TERMINAL_HANDLE', 'term_1')
    monkeypatch.setenv('ORCA_USER_DATA_PATH', '/one')
    monkeypatch.chdir(tmp_path)
    assert Orca('bin/orca').inventory().active == []
    monkeypatch.setenv('ORCA_USER_DATA_PATH', '/another')
    with pytest.raises(OrcaScope):
        Orca('bin/orca').inventory()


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
