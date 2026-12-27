"""C0-01 to C0-03 of SEP-0004 (M-1): what another program says of a failure is in the answer of ``track``, filtered, and
in no table of the journal, which keeps the source, a known code, and that there is a gap.

``gh`` and Orca are programs here, that fail with a marked text. Every value is made up.
"""
import json
import sqlite3
import sys
from contextlib import closing

import pytest

from acp_fixtures import PR, REPO
from sawe.managed import admitted
from sawe_orca.github import GitHub, GitHubError
from sawe_orca.managed import recordable
from sawe_orca.opencode import OpenCode
from sawe_orca.orca import Orca, OrcaError, OrcaMismatch, noted
from sawe_orca.transcript import RuntimeEvidenceError
from test_acquisition import Hall
from test_managed import ISSUE, Desk
from test_review_receipt import Press

MARKERS = ('MARKERONE', 'MARKERTWO', 'MARKERTHREE', '/opt/private')


@pytest.fixture
def text(tmp_path, monkeypatch):
    """Two lines, with a credential, the home of the user and a long end."""
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    return f'MARKERTWO token=MARKERONE at {tmp_path}/home/place\nMARKERTHREE in /opt/private ' + 'x' * 400


@pytest.fixture(params=[Press, Hall], ids=['by contract', 'without one'])
def place(request, tmp_path, capsys):
    return request.param(tmp_path, capsys)


def begun(place):
    dispatch = place.host.dispatch(1, 'reviewer')
    place.register(dispatch, 'technical_review')
    return dispatch


def program(place, name, said, printed=''):
    path = place.path / 'bin' / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(f'#!{sys.executable}\nimport sys\nsys.stdout.write({printed!r})\nsys.stderr.write({said!r})\nsys.exit(4)\n')
    path.chmod(0o755)
    return str(path)


def breaks(place, monkeypatch, source, said, when=lambda args: True, printed=''):
    """``gh`` or ``orca`` is a program that fails, for the commands ``when`` tells."""
    path, real = program(place, source, said, printed), getattr(place, source)
    run = {'gh': GitHub(path), 'orca': Orca(path)}[source]._run
    monkeypatch.setattr(place, source, lambda args: run([path, *args[1:]]) if when(args) else real(args))


def rows(place):
    """Every value of every table."""
    with closing(sqlite3.connect(place.path / 'state/journal.db')) as db:
        tables = [t for t, in db.execute("select name from sqlite_master where type='table'")]
        assert {'operations', 'events', 'attempts'} <= set(tables)
        return {t: json.dumps(db.execute(f'select * from {t}').fetchall(), default=str, ensure_ascii=False) for t in tables}


def unmarked(place):
    assert [(t, m) for t, kept in rows(place).items() for m in MARKERS if m in kept] == []


def shown(told):
    """What an answer says of a failure: one line, short, without the home nor the credential."""
    assert 'MARKERTWO token=*** at ~/place MARKERTHREE' in told and 'MARKERONE' not in told
    assert '\n' not in told and len(told) <= 300


def recorded(place, dispatch):
    return place.run('operation', 'show', dispatch)['observation']


def pull_view(args):
    return args[1:3] == ['pr', 'view']


def graphql(args):
    return args[1:3] == ['api', 'graphql']


def test_C0_01_what_orca_says_of_its_failure_is_shown_and_not_recorded(place, monkeypatch, text):
    dispatch = begun(place)
    breaks(place, monkeypatch, 'orca', text)
    result = place.track(dispatch)
    told = [n for n in result['observation']['notes'] if 'MARKERTWO' in n]
    assert len(told) == 1 and result['observation']['worker']['status'] == 'unknown' and result['state'] == 'submitted'
    shown(told[0])
    assert 'OrcaError: orchestration worker-show exited 4' in recorded(place, dispatch)['notes']
    unmarked(place)


def test_C0_01_a_code_of_orca_is_recorded_only_if_it_is_known(place, monkeypatch, text):
    dispatch = begun(place)
    for code, kept in (('busy', 'busy'), ('MARKERTWO', 'not known')):
        with monkeypatch.context() as patch:
            breaks(place, patch, 'orca', text, printed=json.dumps({'ok': False, 'error': {'code': code, 'message': text}}))
            assert code in ' '.join(place.track(dispatch)['observation']['notes'])
        assert f'OrcaError: orchestration worker-show exited 4 ({kept})' in recorded(place, dispatch)['notes']
    unmarked(place)


def test_C0_01_what_gh_says_as_it_fails_to_read_the_lists_is_shown_and_not_recorded(place, monkeypatch, text):
    dispatch = begun(place)
    breaks(place, monkeypatch, 'gh', text, graphql)
    seen = place.track(dispatch)['observation']
    assert set(seen['unread']) == {'comments', 'reviews'} and 'integrity' not in seen
    for told in seen['unread'].values():
        shown(told)
    assert recorded(place, dispatch)['unread'] == dict.fromkeys(('comments', 'reviews'), 'GitHubError: api graphql exited 4')
    unmarked(place)


def test_C0_01_nor_as_it_fails_to_read_the_pr(tmp_path, capsys, monkeypatch, text):
    press = Press(tmp_path, capsys)
    dispatch = begun(press)
    breaks(press, monkeypatch, 'gh', text, pull_view)
    seen = press.track(dispatch)['observation']
    for told in seen['unread'].values():
        assert told.startswith('the PR was not read: ')
        shown(told)
    assert recorded(press, dispatch)['unread'] == dict.fromkeys(
        ('comments', 'reviews'), 'the PR was not read: GitHubError: pr view exited 4')
    unmarked(press)


def test_C0_01_an_answer_of_another_pr_is_recorded_without_the_name_it_gave(place, monkeypatch, text):
    """``unread`` and, by a contract, ``integrity``, which is in ``notes`` too."""
    dispatch, real = begun(place), place.gh

    def another(args):
        answer = real(args)
        if graphql(args):
            answer = json.loads(answer)
            answer['data']['repository']['nameWithOwner'] = text
        return answer
    monkeypatch.setattr(place, 'gh', another)
    seen = place.track(dispatch)['observation']
    by_contract = isinstance(place, Press)
    noticed = (seen['integrity'], next(n for n in seen['notes'] if 'MARKERTWO' in n)) if by_contract else ()
    for told in (*seen['unread'].values(), *noticed):
        shown(told)
    kept, why = recorded(place, dispatch), f'an answer was of another PR, not about {REPO}#{PR}'
    assert kept['unread'] == {'comments': why, 'reviews': why}
    assert (kept.get('integrity'), why in kept['notes']) == ((why, True) if by_contract else (None, False))
    unmarked(place)


def test_C0_01_nor_the_address_of_what_was_told_in_two_ways(place, monkeypatch, text):
    dispatch, real = begun(place), place.pull.published
    place.pull.post('Ordinary.')

    def twice(asked, size=100):
        answer = json.loads(real(asked, size))
        if ' comments(' in asked['query']:
            page = answer['data']['repository']['pullRequest']['comments']
            page['nodes'] = [{**n, 'url': text, 'body': b} for n in page['nodes'][-1:] for b in ('one', 'another')]
        return json.dumps(answer)
    monkeypatch.setattr(place.pull, 'published', twice)
    shown(place.track(dispatch)['observation']['unread']['comments'])
    assert recorded(place, dispatch)['unread']['comments'] == 'one of them was told in two ways'
    unmarked(place)


@pytest.mark.parametrize('asked', ['session', 'permissions'])
def test_C0_01_what_a_runtime_says_of_its_failure_is_shown_and_not_recorded(tmp_path, capsys, monkeypatch, text, asked):
    """One that is not of this package, which says nothing of what may be kept."""
    desk = Desk(tmp_path, capsys)
    dispatch = begun(desk)

    def fails(*_):
        raise RuntimeEvidenceError(text)
    monkeypatch.setattr(OpenCode, asked, fails)
    shown(next(n for n in desk.track(dispatch)['observation']['notes'] if 'MARKERTWO' in n))
    assert 'RuntimeEvidenceError: not known' in recorded(desk, dispatch)['notes']
    unmarked(desk)


def test_C0_01_nor_as_it_looks_for_the_pr_that_was_opened(tmp_path, capsys, monkeypatch, text):
    desk = Desk(tmp_path, capsys)
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch, target=f'{REPO}#{ISSUE}')
    desk.open_pull(dispatch)
    breaks(desk, monkeypatch, 'gh', text, lambda args: args[-1] == 'createdAt')
    shown(next(n for n in desk.track(dispatch)['observation']['notes'] if 'MARKERTWO' in n))
    assert 'GitHubError: pr view exited 4' in recorded(desk, dispatch)['notes']
    unmarked(desk)


def test_C0_01_nor_the_run_that_orca_tells_instead(tmp_path, capsys, text):
    press = Press(tmp_path, capsys)
    dispatch = begun(press)
    press.host.workers[dispatch]['dispatch']['runId'] = text
    seen = press.track(dispatch)['observation']
    shown(next(n for n in seen['notes'] if 'MARKERTWO' in n))
    assert seen['worker'] == {'status': 'unknown', 'claimed': None, 'identity': 'another_execution'}
    assert any('is told of another run or task, not of run_1 and' in n for n in recorded(press, dispatch)['notes'])
    unmarked(press)


# C0-03: nothing is decided in another way --------------------------------------------------------------------------

@pytest.mark.parametrize('when', [graphql, pull_view], ids=['lists', 'pr'])
def test_C0_03_a_gap_is_recorded_and_nothing_is_given_up_on_it(tmp_path, capsys, monkeypatch, text, when):
    press = Press(tmp_path, capsys)
    dispatch = begun(press)
    press.host.finish(dispatch, 'failed')  # with all read, and nothing published, it would be ``failed``
    with monkeypatch.context() as patch:
        breaks(press, patch, 'gh', text, when)
        result = press.track(dispatch)
        assert result['state'] == 'worker_completed'
        kept = recorded(press, dispatch)
        for observation in (result['observation'], kept):
            state, why = admitted('abandon', 'worker_completed', observation)
            assert state == 'worker_completed' and why.startswith('not all was read: comments: ')
        refused = press.close(dispatch, code=1, bound=('pr', PR))['message']
        assert refused.startswith('operation not abandoned: not all was read: comments: ') and 'token=***' in refused
        assert 'MARKERONE' not in refused and press.operation(dispatch)['state'] == 'worker_completed'
    unmarked(press)
    assert press.track(dispatch)['state'] == 'failed'  # once it is read


def test_C0_03_close_compares_what_it_judged_with_what_is_recorded(tmp_path, capsys, monkeypatch, text):
    """A text that is only in the answer is no other observation: what may be given up is."""
    desk = Desk(tmp_path, capsys)
    dispatch = begun(desk)
    desk.host.finish(dispatch)

    def fails(*_):
        raise RuntimeEvidenceError(text)
    monkeypatch.setattr(OpenCode, 'session', fails)
    assert desk.close(dispatch, bound=('pr', PR))['state'] == 'abandoned'
    unmarked(desk)


def test_C0_03_a_note_of_sawe_stays_as_it_is(place):
    dispatch = begun(place)
    place.host.opencode_up = False
    place.host.workers[dispatch]['dispatch']['id'] = 'ctx_other'
    seen = place.track(dispatch)['observation']
    assert f'Orca answered with another dispatch than {dispatch}' in seen['notes'] or f'invalid worker record for {dispatch}' in seen['notes']
    assert recorded(place, dispatch) == seen  # the same words, in the answer and in the journal


def test_C0_03_an_old_observation_with_a_text_is_read_and_not_rewritten(tmp_path, capsys, text):
    press = Press(tmp_path, capsys)
    dispatch = begun(press)
    press.host.finish(dispatch, 'failed')
    settled = press.track(dispatch)
    assert settled['state'] == 'failed'
    old = {**settled['observation'], 'unread': {'reviews': text}, 'integrity': text, 'notes': [text]}  # as 1.1.0 kept it
    with press.journal.transaction() as connection:
        connection.execute('update operations set observation=?', (json.dumps(old, sort_keys=True),))
    before = rows(press)
    assert press.run('operation', 'show', dispatch)['observation'] == old == press.track(dispatch)['observation']
    assert rows(press) == before
    assert text in admitted('abandon', 'worker_completed', old)[1]


# What an exception lets be recorded ----------------------------------------------------------------------------------

@pytest.mark.parametrize('kind', [OrcaError, OrcaMismatch, GitHubError, RuntimeEvidenceError])
def test_C0_01_what_nobody_vouches_for_is_not_known(kind):
    said = noted(kind('token=MARKERONE MARKERTWO'))
    assert said == 'token=*** MARKERTWO' and recordable({'a': [said]}) == {'a': [f'{kind.__name__}: not known']}
    own = noted(kind('in words of the adapter', ours=True))
    assert recordable((own,)) == [own] == ['in words of the adapter']
