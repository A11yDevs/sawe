"""Which agent served a dispatch on OpenCode, and what it was refused (#119): C-01 to C-05 of docs/specs/1.2.0/especificacao.md.

OpenCode, Orca and GitHub are simulated: no test calls ``opencode``, and no worker is launched.
"""
import json

import pytest

from sawe.journal import Journal
from sawe_orca import permissions
from sawe_orca.dispatch_pilot import permissions_main, pilot_runtime
from sawe_orca.opencode import OpenCode
from sawe_orca.transcript import RuntimeEvidenceError, Session
from test_dispatch_contracts_and_pilot import REPO
from test_documents import needs_opa
from test_managed import desk  # noqa: F401 - fixture
from test_permissions import Ruled
from test_permissions_opencode import SET, Shop

GIVEN = {'ref': {'name': 'code', 'sha256': '0' * 64}, 'set': SET, 'profile': 'developer'}


@pytest.fixture
def shop(tmp_path, capsys):
    return Shop(tmp_path, capsys)


def working(shop):
    """A developer on OpenCode, dispatched with its set, whose session is in its worktree."""
    dispatch = shop.working()
    shop.host.sessions[dispatch]['directory'] = str(shop.tree)
    return dispatch


def also(shop, dispatch, profile):
    """Another agent goes on in the same session."""
    shop.host.sessions[dispatch]['profile'] = profile
    shop.host.say(dispatch, 'Going on.')


def log(shop, *args, runtimes=None):
    found = {'opencode': OpenCode(runner=shop.host.opencode)} if runtimes is None else runtimes
    code = permissions_main(['log', *args], config_dir=shop.path, state_dir=shop.state, profile='p', repository=REPO,
                            runtime=pilot_runtime(REPO, **shop.transports(), validator=shop.validate, runtimes=found))
    out = json.loads(shop.capsys.readouterr().out)
    assert code == 0 and out.keys() == {'requests', 'unread'}, out
    return out


def refuse(shop, dispatch, tool='shell', **given):
    shop.host.say(dispatch, command='x', refused=True)
    part = shop.host.sessions[dispatch]['messages'][-1]['content'][0]
    part['name'], part['state']['input'] = tool, given
    return part


# C-01 and C-02: whether the rules applied --------------------------------------------------------------------------

@pytest.mark.parametrize('acted, unnamed, value', [
    (None, False, None), ((), False, None), ((), True, None),
    (('developer',), False, True), (('developer',), True, None),
    (('reviewer',), False, False), (('reviewer',), True, False), (('developer', 'reviewer'), False, False)], ids=repr)
def test_C01_the_table(acted, unnamed, value):
    told, why = permissions.in_force(GIVEN, None if acted is None else Session('s', [], profiles=acted, unnamed=unnamed))
    assert told is value
    assert (why is None) == (value is True or acted is None)
    if value is False:
        assert 'did not apply' in why and all(name in why for name in acted)


@needs_opa
def test_C01_track_tells_that_the_rules_applied(shop):
    seen = shop.track(working(shop))['observation']
    assert seen['permissions_in_force'] is True and not any('rules of the permission set' in n for n in seen['notes'])


@needs_opa
@pytest.mark.parametrize('first', ['developer', 'reviewer'])
def test_C01_another_agent_is_told_and_C02_judged_as_before(shop, first):
    shop.serves = first
    dispatch = working(shop)
    also(shop, dispatch, 'reviewer')
    seen = shop.track(dispatch)['observation']
    assert seen['permissions_in_force'] is False
    note, = [n for n in seen['notes'] if 'did not apply' in n]
    assert 'code' in note and note.endswith(', '.join(sorted({first, 'reviewer'})))
    assert seen['compatibility']['reason'] == 'another_profile' and seen['compliance']['checks']['profile'] == 'violated'


@needs_opa
def test_C01_a_session_that_is_not_read_leaves_it_unknown_and_keeps_who_was_seen(shop):
    dispatch = working(shop)
    assert shop.track(dispatch)['observation']['permissions_in_force'] is True
    shop.host.opencode_up = False
    seen = shop.track(dispatch)['observation']
    assert seen['permissions_in_force'] is None and seen['session']['profiles'] == ['developer']
    assert 'invalid JSON from opencode session' in seen['notes']


@needs_opa
def test_C01_a_message_without_an_agent_leaves_it_unknown(shop):
    dispatch = working(shop)
    shop.host.say(dispatch, 'Who am I?')
    del shop.host.sessions[dispatch]['messages'][-1]['agent']
    seen = shop.track(dispatch)['observation']
    assert seen['permissions_in_force'] is None and any('is not known' in n for n in seen['notes'])


@needs_opa
def test_C01_a_session_of_an_execution_that_is_not_identified_tells_nothing_of_it(shop, monkeypatch):
    dispatch = working(shop)
    monkeypatch.setattr('sawe_orca.runtime.stateful_observation.identity', lambda *_: (None, ['receipt']))
    assert shop.track(dispatch)['observation']['permissions_in_force'] is None


@needs_opa
def test_C01_what_was_said_before_the_dispatch_is_not_of_it(shop):
    dispatch = working(shop)
    messages = shop.host.sessions[dispatch]['messages']
    messages.insert(0, {**messages[-1], 'agent': 'reviewer'})
    assert shop.track(dispatch)['observation']['permissions_in_force'] is True


def test_C01_an_operation_without_rules_says_nothing_of_them(desk):  # noqa: F811
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch)
    assert 'permissions_in_force' not in desk.track(dispatch)['observation']


@needs_opa
def test_C01_a_set_of_agy_is_not_rules_of_opencode(tmp_path, capsys):
    ruled = Ruled(tmp_path, capsys)
    assert 'permissions_in_force' not in ruled.track(ruled.working())['observation']


# C-03: what is kept of a refusal -----------------------------------------------------------------------------------

@needs_opa
def test_C03_a_refusal_has_its_moment_its_tool_and_its_command_or_path(shop):
    dispatch = working(shop)
    moments = [refuse(shop, dispatch, **given)['time']['ran'] / 1000 for given in (
        {'command': 'git push --force'}, {'tool': 'edit', 'filePath': 'src/a.py', 'newString': 'CONTENT'},
        {'tool': 'write', 'path': 'b.md', 'content': 'CONTENT'}, {'tool': 'patch', 'patchText': 'CONTENT'},
        {'command': "cat > c.md <<'EOF'\nCONTENT\nEOF"}, {'command': 'x' * 400}, {'command': 'curl -H "Authorization: Bearer abc.def"'})]
    shop.host.say(dispatch, command='false', code=1)  # it failed, and nobody refused it
    shop.host.say(dispatch, command='boom', refused=True)
    shop.host.sessions[dispatch]['messages'][-1]['content'][0]['state']['error']['type'] = 'unknown'
    operation = shop.record(dispatch)['operation_id']
    out = log(shop)
    assert out['unread'] == [] and [r['at'] for r in out['requests']] == moments
    assert [(r['tool'], r['asked']) for r in out['requests'][:6]] == [
        ('shell', 'git push --force'), ('edit', 'src/a.py'), ('write', 'b.md'), ('patch', None),
        ('shell', 'cat > c.md << ...'), ('shell', 'x' * 300)]
    assert 'CONTENT' not in json.dumps(out) and 'abc.def' not in json.dumps(out)
    assert {(r['operation'], r['answer'], r['source']) for r in out['requests']} == {(operation, 'rejected', 'opencode_session')}
    shop.track(dispatch)  # what was asked is not copied to the journal (D-120-11)
    assert 'git push --force' not in json.dumps(shop.record(dispatch), default=str)


@needs_opa
def test_C03_a_refusal_without_a_date_is_still_one(shop):
    dispatch = working(shop)
    part = refuse(shop, dispatch, command='git push')
    del part['time'], shop.host.sessions[dispatch]['messages'][-1]['time']
    assert [(r['at'], r['asked']) for r in log(shop)['requests']] == [(None, 'git push')]
    assert shop.track(dispatch)['observation']['session']['refusals'] == {'shell': 1}


# C-04: the log -----------------------------------------------------------------------------------------------------

@needs_opa
def test_C04_the_log_has_both_agents_and_the_file_does_not_change(shop):
    dispatch = working(shop)
    refuse(shop, dispatch, command='git push')
    lines = [{'at': 1.0, 'operation': 'op_agy', 'tool': 'run_command', 'asked': 'ls', 'answer': answer} for answer in ('auto_approve', 'deny')]
    for line in lines:
        permissions.record(shop.state, line)
    before, operation = (shop.state / permissions.LOG).read_bytes(), shop.record(dispatch)['operation_id']
    files = shop.files()
    every = log(shop)['requests']
    assert every[:2] == [{**line, 'source': 'sawe'} for line in lines] and [r['source'] for r in every[2:]] == ['opencode_session']
    assert log(shop, '--refused')['requests'] == every[1:]
    assert log(shop, '--operation', operation)['requests'] == every[2:]
    assert log(shop, '--operation', 'op_agy')['requests'] == every[:2]
    assert (shop.state / permissions.LOG).read_bytes() == before and shop.files() == files


def test_C04_an_operation_of_opencode_without_a_set_is_there_too(desk):  # noqa: F811
    dispatch, other = desk.host.dispatch(1, 'developer'), desk.host.dispatch(2, 'developer', runtime='pi', directory='/w/pr-2')
    desk.register(dispatch)
    desk.register(other)
    desk.host.say(dispatch, command='git push', refused=True)
    refused, unread = permissions.refused_by_opencode(desk.path / 'state', OpenCode(runner=desk.host.opencode))
    assert [r['asked'] for r in refused] == ['git push'] and unread == []


# C-05: what was not read is told -----------------------------------------------------------------------------------

def broken(shop, dispatch, how):
    session = shop.host.sessions[dispatch]
    if how == 'no answer':
        shop.host.opencode_up = False
    elif how == 'gone':
        del shop.host.sessions[dispatch]
    elif how == 'unknown form':
        session['messages'][-1]['time'] = 'today'


@needs_opa
@pytest.mark.parametrize('args', [(), ('--refused',), ('--operation',)], ids=repr)
@pytest.mark.parametrize('how, why', [
    ('no answer', 'invalid JSON'), ('gone', 'no single session'), ('unknown form', 'form that is not known'), ('no reader', 'nothing here reads')])
def test_C05_a_session_that_is_not_read_is_told_with_its_operation(shop, how, why, args):
    dispatch = working(shop)
    refuse(shop, dispatch, command='git push')
    operation = shop.record(dispatch)['operation_id']
    broken(shop, dispatch, how)
    out = log(shop, *args, *([operation] if '--operation' in args else []), runtimes={} if how == 'no reader' else None)
    assert out['requests'] == [] and [u['operation'] for u in out['unread']] == [operation] and why in out['unread'][0]['why']


@needs_opa
def test_C05_one_that_is_not_read_does_not_hide_another(shop, monkeypatch):
    dispatch = working(shop)
    refuse(shop, dispatch, command='git push')
    first = shop.record(dispatch)
    monkeypatch.setattr(permissions.JournalReading, 'every', lambda self: [first, {**first, 'operation_id': 'op_other'}])
    monkeypatch.setattr(permissions.JournalReading, 'attempts', lambda self, name: [
        {'number': first['attempt'], 'receipt': '{}' if name == first['operation_id'] else None}])
    out = log(shop)
    assert [r['operation'] for r in out['requests']] == [first['operation_id']]
    assert out['unread'] == [{'operation': 'op_other', 'why': 'its execution is not identified (receipt)'}]


@needs_opa
@pytest.mark.parametrize('state, dispatch_id, told', [('not_committed', None, 0), ('uncertain', None, 1), ('intended', None, 1)])
def test_C05_only_what_is_known_not_to_have_started_has_nothing_to_read(shop, monkeypatch, state, dispatch_id, told):
    row = {**shop.record(working(shop)), 'state': state, 'dispatch_id': dispatch_id}
    monkeypatch.setattr(permissions.JournalReading, 'every', lambda self: [row])
    assert len(log(shop)['unread']) == told


def test_C05_a_journal_that_is_not_read_is_no_empty_one(shop):
    (shop.state / 'journal.db').write_text('not a journal')
    unread, = log(shop)['unread']
    assert unread['operation'] is None and 'journal cannot be read' in unread['why']


def test_C05_without_a_journal_there_is_nothing_to_read(tmp_path):
    assert permissions.refused_by_opencode(tmp_path, None) == ([], []) and list(tmp_path.iterdir()) == []


def test_C05_what_the_runtime_wrote_is_shown_without_its_credentials(shop, monkeypatch):
    row = {'operation_id': 'op_1', 'state': 'submitted', 'attempt': 1, 'dispatch_id': 'ctx_1', 'origin': 'sawe',
           'expectation': json.dumps({'started_at': 1.0, 'permissions': GIVEN, 'execution': {'worktree': 'repo::/w', 'runtime': {'launched': 'opencode'}}})}
    monkeypatch.setattr(permissions.JournalReading, 'every', lambda self: [row])
    monkeypatch.setattr(permissions.JournalReading, 'attempts', lambda self, _: [{'number': 1, 'receipt': '{}'}])

    class Broken:
        def session(self, *_):
            raise RuntimeEvidenceError('token=abcdef')
    assert log(shop, runtimes={'opencode': Broken()})['unread'] == [{'operation': 'op_1', 'why': 'token=***'}]
