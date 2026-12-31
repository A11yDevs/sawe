"""v0.8.0, Frente A (#68, phase 2), T8 to T12: what 1.4.0 kept of it.

V08-R3: the body of a PR into an integration branch says which issue it closes (``closes_issue_body``). V08-R4: the sessions of
Claude Code, read only (``ClaudeCode``). V08-R1 and R2, on whom a dispatch was authorized for and what it superseded, left with the
dispatch (SEP-0006, E1-c).

Orca, GitHub and the runtimes are simulated: no worker is launched and nothing reaches GitHub.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

from acp_fixtures import H2, PR, REPO
from sawe_dev import units
from sawe_dev.units import closing_issues_from_body
from sawe_orca.claude import ClaudeCode, slug
from sawe_orca.opencode import OpenCode
from sawe_orca.pi import Pi
from sawe_orca.runtime import OrcaRuntime, _integration_branches
from sawe_orca.transcript import RuntimeEvidenceError
from test_managed import ISSUE, Desk, status


# T8: what the body of a PR says it closes --------------------------------------------------------------------------

@pytest.mark.parametrize('body, expected', [
    ('Closes #12', [12]), ('closes: #12', [12]), ('CLOSE #1\nclosed #2\nfix #3\nfixes #4\nfixed #5', [1, 2, 3, 4, 5]),
    ('resolve #6, resolves #7 and Resolved #8', [6, 7, 8]), ('Fixes:   #9', [9]),
    (f'Closes {REPO}#10', [10]), (f'closes {REPO.upper()}#11', [11]), ('closes other/repo#12', []),
    ('```\ncloses #13\n```\nfixes #14', [14]), ('~~~\ncloses #15\n~~~', []),
    ('````\ncloses #16\n```\ncloses #17\n````\nfixes #18', [18]), ('~~~\n```\ncloses #19\n~~~\nfix #20', [20]),
    ('use `closes #21` and ``fixes #22`` here; fix #23', [23]), ('xcloses #24 closes#25 closes #0 closes #26a', []),
    ('closes #27 and closes #27', [27]), ('', []), (None, []), (42, []), ('mentions #28 only', [])])
def test_T8_the_issues_a_body_closes(body, expected):
    assert closing_issues_from_body(body, REPO) == expected


# T9: an integration branch the profile names ------------------------------------------------------------------------

def _associated(tmp_path, capsys, *, body, closing=(), base='develop', **config):
    desk = Desk(tmp_path, capsys, **config)
    desk.pull.body, desk.pull.closing = body, list(closing)
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch, target=f'{REPO}#{ISSUE}')
    if base != 'develop':
        original = desk.pull.gh
        desk.pull.gh = lambda args: json.dumps({**json.loads(original(args)), 'baseRefName': base}) if (
            'closingIssuesReferences' in ','.join(map(str, args))) else original(args)
    return desk, desk.run('operation', 'associate', dispatch, '--profile', 'p', '--pr', str(PR))


def test_T9_without_integration_branches_the_body_is_only_declared(tmp_path, capsys):
    assert _associated(tmp_path, capsys, body=f'Closes #{ISSUE}')[1]['pr_basis'] == 'declared'


def test_T9_into_an_integration_branch_the_body_closes_the_issue(tmp_path, capsys):
    desk, found = _associated(tmp_path, capsys, body=f'Closes #{ISSUE}', integration_branches=['develop'])
    assert found['pr_basis'] == 'closes_issue_body'
    event = [e for e in desk.run('operation', 'show', desk.host.workers and next(iter(desk.host.workers)))['events']
             if e['kind'] == 'associated'][-1]
    detail = json.loads(event['detail'])
    assert (detail['basis'], detail['verified']) == ('closes_issue_body', True)
    assert units.VERIFIED['closes_issue_body'] is True
    assert units.ASSOCIATIONS.index('declared') < units.ASSOCIATIONS.index('closes_issue_body') < units.ASSOCIATIONS.index('closes_issue')


def test_T9_github_closing_still_comes_first(tmp_path, capsys):
    assert _associated(tmp_path, capsys, body=f'Closes #{ISSUE}', closing=[ISSUE],
                       integration_branches=['develop'])[1]['pr_basis'] == 'closes_issue'


@pytest.mark.parametrize('body, config', [(f'```\nCloses #{ISSUE}\n```', ['develop']), (f'Closes #{ISSUE + 1}', ['develop']),
                                          (f'Closes other/repo#{ISSUE}', ['develop']), (f'Closes #{ISSUE}', ['main'])])
def test_T9_what_is_not_this_issue_into_an_integration_branch_is_declared(tmp_path, capsys, body, config):
    assert _associated(tmp_path, capsys, body=body, integration_branches=config)[1]['pr_basis'] == 'declared'


def test_T9_next_tells_the_association_by_its_own_name(tmp_path, capsys):
    desk = Desk(tmp_path, capsys, issue=ISSUE, integration_branches=['develop'])
    desk.pull.body = f'Fixes #{ISSUE}'
    assert desk.next()['issue_association'] == 'closes_issue_body'
    desk.pull.closing = [ISSUE]
    assert desk.next()['issue_association'] == 'verified'


def test_T9_next_without_the_key_is_unchanged(tmp_path, capsys):
    desk = Desk(tmp_path, capsys, issue=ISSUE)
    desk.pull.body = f'Fixes #{ISSUE}'
    assert desk.next()['issue_association'] == 'unverified'


@pytest.mark.parametrize('value', ['develop', [''], [1], {'develop': True}, ['develop', None]])
def test_T9_integration_branches_is_a_list_of_branch_names(value):
    with pytest.raises(ValueError, match='integration_branches'):
        _integration_branches({'integration_branches': value})
    assert _integration_branches({}) == frozenset() and _integration_branches({'integration_branches': None}) == frozenset()
    assert _integration_branches({'integration_branches': ['develop', 'release']}) == {'develop', 'release'}


# T10: a Claude Code session confirms what its worker did ------------------------------------------------------------

def _iso(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat().replace('+00:00', 'Z')


def claude_lines(dispatch, session, *, cwd=None, session_id=None):
    """The session as Claude Code writes it: the brief, what the agent wrote and ran, and what each command answered."""
    cwd, session_id = cwd or session['directory'], session_id or f'sess-{dispatch}'
    head = {'cwd': cwd, 'sessionId': session_id, 'isSidechain': False}
    lines = [{'type': 'summary', 'summary': 'not a message'}]
    for item in session['pi']:
        at = _iso(item['timestamp'] if item['timestamp'] > 10 ** 9 else datetime.now(timezone.utc).timestamp() * 1000)
        if item['role'] == 'user':
            lines.append({**head, 'type': 'user', 'timestamp': at, 'message': {'role': 'user', 'content': strings_of(item)}})
        elif item['role'] == 'assistant':
            parts = [({'type': 'text', 'text': p['text']} if p['type'] == 'text' else
                      {'type': 'tool_use', 'id': p['id'], 'name': 'Bash', 'input': {'command': p['arguments']['command']}})
                     for p in item['content']]
            lines.append({**head, 'type': 'assistant', 'timestamp': at,
                          'message': {'role': 'assistant', 'model': session['model'], 'content': parts}})
        else:
            lines.append({**head, 'type': 'user', 'timestamp': at, 'message': {'role': 'user', 'content': [
                {'type': 'tool_result', 'tool_use_id': item['toolCallId'], 'content': item['content'][0]['text'],
                 **({'is_error': item['isError']} if 'isError' in item else {})}]}})
    # A side conversation that names the dispatch is not the worker's own.
    lines.append({**head, 'type': 'user', 'isSidechain': True, 'timestamp': _iso(1), 'message': {'content': 'ctx_other'}})
    return lines


def strings_of(item):
    return '\n'.join(p['text'] for p in item['content'] if p.get('type') == 'text')


class ClaudeDesk(Desk):
    """A desk whose workers may run in Claude Code, whose sessions it keeps where Claude Code does."""

    def __init__(self, path, capsys, **config):
        super().__init__(path, capsys, **config)
        self.claude = path / 'claude'

    def save_claude(self):
        for dispatch, session in self.host.sessions.items():
            if session['runtime'] == 'claude':
                folder = self.claude / slug(session['directory'])
                folder.mkdir(parents=True, exist_ok=True)
                body = ''.join(json.dumps(x) + '\n' for x in claude_lines(dispatch, session))
                (folder / f'{dispatch}.jsonl').write_text(body + '{"type": "assist', encoding='utf-8')

    def run(self, *args, code=0):
        self.host.save_pi()
        self.save_claude()
        from sawe.cli import main
        runtime = OrcaRuntime(**self.transports(), validator=lambda report: True, runtimes={
            'opencode': OpenCode(runner=self.host.opencode), 'pi': Pi(self.host.pi), 'claude': ClaudeCode(self.claude)})
        got = main(['--config-dir', str(self.path), '--state-dir', str(self.path / 'state'), *args],
                   **self.composition(runtime))
        out = json.loads(self.capsys.readouterr().out)
        assert got == code, out
        return out


CLAUDE_MODEL = 'claude-sonnet-5'


def test_T10_a_claude_session_confirms_the_delivery_and_track_commits(tmp_path, capsys):
    desk = ClaudeDesk(tmp_path, capsys)
    dispatch = desk.host.dispatch(1, None, runtime='claude', model=CLAUDE_MODEL, asked=CLAUDE_MODEL)
    desk.register(dispatch, target=f'{REPO}#{ISSUE}')
    assert status(desk.track(dispatch))[:2] == ('submitted', 'running')
    desk.host.say(dispatch, command='git commit -m "feat: x"', answer=f'[topic {H2[:7]}] feat: x\n 1 file changed\n')
    desk.open_pull(dispatch)                       # gh pr create
    desk.deliver(dispatch)                         # git push, and gh pr comment with the report
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    seen = result['observation']
    assert status(result)[:4] == ('committed', 'ended', 'confirmed', 'proven'), seen
    assert seen['pr'] == PR and seen['association'] == 'created_by_operation'
    assert seen['session']['models'] == [CLAUDE_MODEL] and seen['session']['profiles'] == []
    assert seen['session']['id'] == f'sess-{dispatch}'
    assert list(seen['delivery']['evidence'].values()) == [
        {'succeeded': True, 'published': True, 'exclusive': True, 'unedited': True}]


def test_T10_each_command_is_one_step_with_its_answer_and_how_it_ended(tmp_path):
    root, directory = tmp_path, '/w/pr-1'
    folder = root / slug(directory)
    folder.mkdir(parents=True)
    head = {'cwd': directory, 'sessionId': 's-1'}
    entries = [
        {**head, 'type': 'user', 'timestamp': '2026-12-19T10:00:00Z', 'message': {'content': 'Dispatch ctx_1. Go.'}},
        {**head, 'type': 'assistant', 'timestamp': '2026-12-19T10:00:01Z', 'message': {'model': 'm', 'content': [
            {'type': 'text', 'text': 'pushing'}, {'type': 'tool_use', 'id': 't1', 'name': 'Bash',
                                                  'input': {'command': 'git push origin HEAD:topic'}},
            {'type': 'tool_use', 'id': 't2', 'name': 'Read', 'input': {'file_path': '/x'}}]}},
        {**head, 'type': 'user', 'timestamp': '2026-12-19T10:00:03Z', 'message': {'content': [
            {'type': 'tool_result', 'tool_use_id': 't1', 'content': 'pushed', 'is_error': False},
            {'type': 'tool_result', 'tool_use_id': 't2', 'content': 'file'},
            {'type': 'tool_result', 'tool_use_id': 'unknown', 'content': 'x'}]}},
        {**head, 'type': 'assistant', 'message': {'model': 'm2', 'content': [{'type': 'text', 'text': 'no date'}]}}]
    (folder / 'a.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in entries))
    session = ClaudeCode(root).session(directory, 'ctx_1', 0)
    begin = datetime(2026, 12, 19, 10, 0, 1, tzinfo=timezone.utc).timestamp()
    assert session.id == 's-1' and set(session.models) == {'m', 'm2'}
    assert [(s.began, s.written, s.ended, s.answer, s.ok) for s in session.steps] == [
        (begin, 'pushing', None, '', None), (begin, 'git push origin HEAD:topic', None, '', None),
        (begin, 'git push origin HEAD:topic', begin + 2, 'pushed', True)]


def test_T10_the_default_runtime_reads_claude_code():
    runtime = OrcaRuntime()
    assert isinstance(runtime.runtimes['claude'], ClaudeCode)
    assert runtime.runtimes['claude'].root == Path.home() / '.claude/projects'


# T11: what is not the worker's own session in its directory is none -------------------------------------------------

def _write(root, directory, name, entries, tail='', mtime=None):
    folder = root / slug(directory)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{name}.jsonl'
    path.write_text(''.join(json.dumps(e) + '\n' for e in entries) + tail, encoding='utf-8')
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def _brief(directory='/w/pr-1', dispatch='ctx_1', **change):
    return {'type': 'user', 'cwd': directory, 'sessionId': 's', 'timestamp': '2026-12-19T10:00:00Z',
            'message': {'content': f'Dispatch {dispatch}.'}, **change}


def _said(directory='/w/pr-1', **change):
    return {'type': 'assistant', 'cwd': directory, 'timestamp': '2026-12-19T10:00:01Z',
            'message': {'model': 'm', 'content': [{'type': 'text', 'text': 'hello'}]}, **change}


def test_T11_a_side_conversation_is_not_the_workers(tmp_path):
    _write(tmp_path, '/w/pr-1', 'a', [_brief(isSidechain=True), _said(isSidechain=True)])
    assert ClaudeCode(tmp_path).session('/w/pr-1', 'ctx_1', 0) is None


def test_T11_a_truncated_last_line_is_left_out_and_a_broken_one_is_unreadable(tmp_path):
    _write(tmp_path, '/w/pr-1', 'a', [_brief(), _said()], tail='{"type": "assist')
    assert ClaudeCode(tmp_path).session('/w/pr-1', 'ctx_1', 0) is not None
    folder = tmp_path / slug('/w/pr-1')
    (folder / 'a.jsonl').write_text(json.dumps(_brief()) + '\n{"broken\n' + json.dumps(_said()) + '\n')
    with pytest.raises(RuntimeEvidenceError, match='unreadable Claude session: JSONDecodeError'):
        ClaudeCode(tmp_path).session('/w/pr-1', 'ctx_1', 0)


def test_T11_what_a_tool_answered_is_never_a_brief(tmp_path):
    answer = {'type': 'user', 'cwd': '/w/pr-1', 'timestamp': '2026-12-19T10:00:00Z', 'message': {'content': [
        {'type': 'tool_result', 'tool_use_id': 't', 'content': 'Dispatch ctx_1.'}]}}
    _write(tmp_path, '/w/pr-1', 'a', [_brief(dispatch='ctx_other'), answer, _said()])
    assert ClaudeCode(tmp_path).session('/w/pr-1', 'ctx_1', 0) is None


@pytest.mark.parametrize('cwds', [('/w/pr_1', '/w/pr_1'), ('/w/pr-1', '/w/pr_1'), (None, None)])
def test_T11_a_directory_with_the_same_slug_is_another(tmp_path, cwds):
    assert slug('/w/pr_1') == slug('/w/pr-1')
    _write(tmp_path, '/w/pr-1', 'a', [_brief(directory=cwds[0]), _said(directory=cwds[1])])
    assert ClaudeCode(tmp_path).session('/w/pr-1', 'ctx_1', 0) is None


def test_T11_a_trailing_slash_is_the_same_directory(tmp_path):
    _write(tmp_path, '/w/pr-1', 'a', [_brief(directory='/w/pr-1'), _said(directory='/w/pr-1')])
    assert ClaudeCode(tmp_path).session('/w/pr-1/', 'ctx_1', 0) is not None


def test_T11_none_or_two_sessions_are_no_session(tmp_path):
    reader = ClaudeCode(tmp_path)
    assert reader.session('/w/pr-1', 'ctx_1', 0) is None                      # no folder
    _write(tmp_path, '/w/pr-1', 'a', [_brief(dispatch='ctx_2'), _said()])
    assert reader.session('/w/pr-1', 'ctx_1', 0) is None                      # none names it
    _write(tmp_path, '/w/pr-1', 'b', [_brief(), _said()])
    assert reader.session('/w/pr-1', 'ctx_1', 0) is not None
    _write(tmp_path, '/w/pr-1', 'c', [_brief(), _said()])
    assert reader.session('/w/pr-1', 'ctx_1', 0) is None                      # two do: none is


def test_T11_a_session_older_than_the_dispatch_is_not_its(tmp_path):
    _write(tmp_path, '/w/pr-1', 'a', [_brief(), _said()], mtime=1_000)
    assert ClaudeCode(tmp_path).session('/w/pr-1', 'ctx_1', 2_000) is None
    assert ClaudeCode(tmp_path).session('/w/pr-1', 'ctx_1', 500) is not None


# T12: the boundaries ---------------------------------------------------------------------------------------------------

def test_T12_the_claude_reader_and_the_kernel_stay_in_their_layers():
    claude = (Path(__file__).parents[1] / 'src/sawe_orca/claude.py').read_text()
    assert 'subprocess' not in claude and 'open(' not in claude.replace('read_text', '')
    kernel = ''.join(p.read_text() for p in (Path(__file__).parents[1] / 'src/sawe').rglob('*.py'))
    assert 'claude' not in kernel.casefold() and 'closes_issue_body' not in kernel
