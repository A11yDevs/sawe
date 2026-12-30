"""One authorization for one review (#106, PR B of 1.1.0): B-01 to B-08 of docs/specs/1.1.0/especificacao.md.

``purposes`` in a scoped grant, at the dispatch and at the publication, and ``python -m sawe_orca.grants review``, which
writes one after a human types it. Orca and GitHub are simulated: no worker is launched and nothing reaches GitHub.
"""
import json
import os
import pty
import re
import select
import sqlite3
import stat
import subprocess
import sys
import termios
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from acp_fixtures import BASE, H1, H3, PR, REPO
from sawe.authorization import parameters_digest
from sawe_orca import grants
from sawe_orca.adapter import ATTESTATIONS
from sawe_orca.github import GitHub
from sawe_orca.review_transport import TransportRefused
from test_dispatch_contracts_and_pilot import AGENT, DROP, ISSUE_TARGET, architect, argv
from test_documents import needs_opa
from test_managed import MODEL, TARGET
from test_review_receipt import COMMITTED, told, written
from test_v080_frente_a import SCOPE, Scoped, denied, scoped_grant, submitted

SRC = Path(__file__).parents[1] / 'src'
BOTH = ('dispatch_reviewer', 'publish_review')
NO_PURPOSES = [None, [], '', 'technical_review', {'technical_review': True}, True, ['technical_review', 7], ['technical_review', '']]


@pytest.fixture
def yard(tmp_path, capsys):
    return Scoped(tmp_path, capsys)


@pytest.fixture
def office(tmp_path, capsys):
    return architect(Scoped(tmp_path, capsys))


def one_review(**change):
    return scoped_grant(BOTH, **{'purposes': ['technical_review'], **change})


def unpublished(yard, dispatch, body, grant, reason='UNAUTHORIZED_PUBLICATION'):
    code, out = yard.publish_with(dispatch, body, grant)
    assert code == 2 and out['status'] == 'denied' and reason in out['reasons'], out
    assert yard.posted == []


# B-01 to B-04: the purposes of a scoped grant ---------------------------------------------------------------------

@needs_opa
def test_B01_B02_one_grant_dispatches_and_publishes_its_review_and_is_kept(yard):
    grant = one_review()
    yard.grants(grant)
    before = yard.grant.read_bytes()
    dispatch = submitted(yard, *argv())
    assert yard.grant.read_bytes() == before  # B-07: no host takes it away after the dispatch
    code, out = yard.publish_with(dispatch, written(), grant)
    assert code == 0 and out['receipt']['outcome'] == 'answered' and len(yard.posted) == 1
    assert yard.grant.read_bytes() == before and json.loads((yard.path / 'host/publish.json').read_text()) == grant
    assert told(yard.ends(dispatch)) == COMMITTED
    code, out = yard.publish_with(dispatch, written(), grant)
    assert code == 2 and 'ALREADY_CALLED' in out['reasons'] and len(yard.posted) == 1


@needs_opa
def test_B01_a_purpose_that_is_not_named_is_not_dispatched(office):
    office.grants(scoped_grant(['dispatch_architect'], purposes=['reassessment']))
    denied(office, *argv('architectural_review'))
    assert office.started == []
    office.grants(scoped_grant(['dispatch_architect'], purposes=['reassessment', 'architectural_review']))
    submitted(office, *argv('architectural_review'))


@needs_opa
def test_B02_only_what_this_grant_dispatched_is_published(yard):
    yard.grants(one_review())
    dispatch = submitted(yard, *argv())
    unpublished(yard, dispatch, written(), one_review(authority_id='another'))
    unpublished(yard, dispatch, written(), one_review(purposes=['architectural_review']))
    unpublished(yard, dispatch, written(), scoped_grant(purposes=['technical_review']))


@needs_opa
def test_B03_without_purposes_another_grant_still_publishes(yard):
    yard.grants(scoped_grant())
    dispatch = submitted(yard, *argv())
    code, out = yard.publish_with(dispatch, written(), scoped_grant(['publish_review'], authority_id='another'))
    assert code == 0 and out['receipt']['outcome'] == 'answered'


@needs_opa
@pytest.mark.parametrize('purposes', NO_PURPOSES, ids=repr)
def test_B04_purposes_that_name_none_authorize_nothing(yard, purposes):
    yard.grants(one_review(purposes=purposes))
    denied(yard, *argv())
    assert yard.started == []
    yard.grants(one_review())
    unpublished(yard, submitted(yard, *argv()), written(), one_review(purposes=purposes))


# The situations of §5 when the review is published ----------------------------------------------------------------

@needs_opa
def test_an_expired_grant_publishes_nothing_and_an_exact_one_still_does(yard):
    yard.grants(one_review())
    dispatch = submitted(yard, *argv())
    unpublished(yard, dispatch, written(), one_review(expires_at='2000-01-01T00:00:00Z'))
    code, out = yard.publish(dispatch, written())  # an exact authorization of this text, as before
    assert code == 0 and out['receipt']['outcome'] == 'answered'


@needs_opa
@pytest.mark.parametrize('moved', ['head', 'base'])
def test_a_review_of_other_revisions_is_not_published(yard, moved):
    yard.grants(one_review())
    dispatch = submitted(yard, *argv())
    setattr(yard.pull, moved, H3)
    unpublished(yard, dispatch, written(), one_review(), 'SNAPSHOT_NOT_CURRENT')


@needs_opa
@pytest.mark.parametrize('body', [written('architectural-review'), written(head=H3), 'not a report'],
                         ids=['type', 'revision', 'none'])
def test_a_report_that_is_not_the_one_asked_for_is_not_published(yard, body):
    yard.grants(one_review())
    unpublished(yard, submitted(yard, *argv()), body, one_review(), 'REPORT_NOT_ADMISSIBLE')


@needs_opa
def test_B08_purposes_open_nothing_to_a_developer(yard):
    grant = scoped_grant(['dispatch_developer', 'publish_review'], purposes=['implementation', 'correction'])
    for target, revisions in ((TARGET, {}), (ISSUE_TARGET, {'head': None})):
        yard.grants({**grant, 'target': target})
        denied(yard, *argv('implementation', target, **revisions))
    assert yard.started == []


@needs_opa
@pytest.mark.parametrize('told', [True, False], ids=['with the grant', 'without'])
def test_B02_an_operation_registered_from_outside_is_not_published(yard, told):
    """R110-01 and R110-02: SAWE did not dispatch it, whatever authority it was registered with, or with none."""
    grant = one_review()
    yard.grants(grant)
    dispatch = yard.host.dispatch(1, 'reviewer')
    yard.run(*(['--authorization', str(yard.grant)] if told else []), 'operation', 'register', TARGET, '--profile', 'p',
             '--dispatch', dispatch, '--purpose', 'technical_review')
    record = yard.record(dispatch)
    assert (record['origin'], record['authority_id']) == ('external', 'human-1' if told else None)
    unpublished(yard, dispatch, written(), grant)
    without = {k: v for k, v in grant.items() if k != 'purposes'}  # B-03: as in 1.0.0
    code, out = yard.publish_with(dispatch, written(), without)
    assert code == 0 and out['receipt']['outcome'] == 'answered'


@needs_opa
@pytest.mark.parametrize('column, value', [('authority_id', None), ('origin', 'external')])
def test_B02_the_record_has_to_say_who_dispatched_it_and_with_what(yard, column, value):
    """R110-01 and R110-02: each guard on its own, on a dispatch that would be published otherwise."""
    yard.grants(one_review())
    dispatch = submitted(yard, *argv())
    with sqlite3.connect(yard.path / 'state/journal.db') as db:
        db.execute(f'update operations set {column} = ?', (value,))
    assert yard.record(dispatch)[column] == value
    unpublished(yard, dispatch, written(), one_review())


@needs_opa
def test_B02_what_an_exact_grant_of_the_same_id_dispatched_is_not_published(yard):
    yard.authorize()
    dispatch = submitted(yard, *argv())
    assert yard.record(dispatch)['authority_id'] == one_review()['authority_id']
    unpublished(yard, dispatch, written(), one_review())


# B-05 and B-06: the command ---------------------------------------------------------------------------------------

class Typed:
    """A stream that is, or is not, a terminal where somebody types ``line``."""

    def __init__(self, line='', terminal=True, before=lambda: None):
        self.line, self.terminal, self.before, self.shown = line, terminal, before, ''

    def fileno(self):
        return -1

    def isatty(self):
        return self.terminal

    def readline(self):
        self.before()
        return self.line

    def write(self, text):
        self.shown += text

    def flush(self):
        pass


class Reached:
    """A connection to GitHub that can be made, and has only to be closed."""

    closed = 0

    def close(self):
        Reached.closed += 1


@pytest.fixture(autouse=True)
def unflushed(monkeypatch):
    """A simulated terminal has nothing to discard; the process on a pseudo-terminal does it for real."""
    monkeypatch.setattr(grants.termios, 'tcflush', lambda *_: None)


@pytest.fixture
def desk(yard, monkeypatch):
    """``grants review`` for the PR of the yard: (code, answer, what was shown)."""
    def ask(line='AUTHORIZE\n', *extra, terminal=True, screen=True, before=lambda: None, target=TARGET, **change):
        asked = {'--profile': 'p', '--purpose': 'technical_review', '--agent': AGENT, '--model': MODEL,
                 '--output': str(yard.path / 'host/review.json'), '--config-dir': str(yard.path), **change}
        seen = Typed(terminal=screen)
        monkeypatch.setattr(sys, 'stdin', Typed(line, terminal, before))
        monkeypatch.setattr(sys, 'stderr', seen)
        code = grants.main(['review', target, *(x for k, v in asked.items() if v is not DROP for x in (k, v)), *extra],
                           github=GitHub(runner=yard.gh), reach=ask.reach)
        return code, json.loads(yard.capsys.readouterr().out), seen.shown
    ask.output, ask.reach = yard.path / 'host/review.json', Reached
    return ask


def refused(desk, *args, why, **kwargs):
    code, out, shown = desk(*args, **kwargs)
    assert code == 1 and out['status'] == 'error' and why in out['message'], out
    assert not desk.output.exists()
    return shown


@needs_opa
def test_B05_what_a_human_types_once_dispatches_and_publishes_the_review(yard, desk):
    code, out, shown = desk()
    assert code == 0 and out['status'] == 'written' and out['authorization'] == str(desk.output), out
    for seen in (TARGET, H1, BASE, 'technical_review', AGENT, MODEL, out['expires_at'], '4 h', '--supersedes',
                 *grants._ATTESTED.values()):
        assert seen in shown, seen
    grant = json.loads(desk.output.read_text())
    assert re.fullmatch('review-[0-9a-f]{32}', out['authority_id'])
    assert all(value in shown for value in grant['configuration'].values())
    assert set(grant.pop('configuration')) == {'schema', 'bindings', 'policy', 'implementation', 'profile'}  # C3g
    assert grant == {  # R110-03: all of it, so that it authorizes nothing that was not shown
        'approved': True, 'authority_id': out['authority_id'], 'expires_at': out['expires_at'], 'profile': 'p', 'target': TARGET,
        'grant_mode': 'scoped', 'capabilities': ['dispatch_reviewer', 'publish_review'], 'purposes': ['technical_review'],
        'scope_digest': parameters_digest(SCOPE), 'allowed_agents': [AGENT], 'allowed_models': [MODEL],
        **dict.fromkeys(ATTESTATIONS, True)}
    yard.grants(grant)
    dispatch = submitted(yard, *argv(head=out['head'], base=out['base']))
    code, answer = yard.publish_with(dispatch, written(), grant)
    assert code == 0 and answer['receipt']['outcome'] == 'answered' and len(yard.posted) == 1


@needs_opa
def test_B05_an_architect_is_authorized_the_same_way(office, monkeypatch):
    monkeypatch.setattr(sys, 'stdin', Typed('AUTHORIZE\n'))
    monkeypatch.setattr(sys, 'stderr', Typed())
    output = office.path / 'host/review.json'
    assert grants.main(['review', TARGET, '--profile', 'p', '--purpose', 'architectural_review', '--agent', AGENT, '--model', MODEL,
                        '--output', str(output), '--config-dir', str(office.path)], github=GitHub(runner=office.gh), reach=Reached) == 0
    office.capsys.readouterr()
    grant = json.loads(output.read_text())
    assert (grant['capabilities'], grant['purposes']) == (['dispatch_architect', 'publish_review'], ['architectural_review'])
    office.grants(grant)
    submitted(office, *argv('architectural_review'))


@pytest.mark.parametrize('line', ['', '\n', 'sim\n', 'authorize\n', 'AUTHORIZE all\n', 'AUTORIZO\n'])
def test_B05_nothing_is_written_unless_the_word_is_typed(desk, line):
    refused(desk, line, why='not authorized')


@pytest.mark.parametrize('streams', [{'terminal': False}, {'screen': False}])
def test_B05_without_a_terminal_nobody_authorizes(desk, streams):
    assert refused(desk, why='terminal', **streams) == ''


def test_B05_the_file_is_new_private_and_never_written_over(desk, yard):
    mask = os.umask(0)
    try:
        first = desk()[1]
    finally:
        os.umask(mask)
    kept = desk.output.read_bytes()
    assert stat.S_IMODE(desk.output.stat().st_mode) == 0o600
    code, out, shown = desk()
    assert code == 1 and 'already exists' in out['message'] and shown == '' and desk.output.read_bytes() == kept
    second = desk(**{'--output': str(yard.path / 'host/second.json')})[1]
    assert second['authority_id'] != first['authority_id']


@pytest.mark.parametrize('link', [False, True])
def test_B05_a_file_that_appears_while_it_is_typed_is_not_written_over(desk, yard, link):
    other = yard.path / 'host/other'
    other.write_text('kept')
    code, out, _ = desk(before=lambda: desk.output.symlink_to(other) if link else desk.output.write_text('kept'))
    assert code == 1 and 'already exists' in out['message']
    assert desk.output.read_text() == other.read_text() == 'kept' and desk.output.is_symlink() == link


def test_B05_a_file_that_could_not_be_written_whole_is_not_left(desk, monkeypatch):
    def full(*_):
        raise OSError('no space left')
    monkeypatch.setattr(grants.os, 'fchmod', full)
    refused(desk, why='no space left')


@pytest.mark.parametrize('hours, valid', [(DROP, 4), ('1', 1), ('8', 8)])
def test_B06_it_is_valid_for_4_hours_and_for_8_at_most(desk, hours, valid):
    before = datetime.now(timezone.utc)
    code, out, shown = desk(**{'--hours': hours})
    expires = datetime.fromisoformat(json.loads(desk.output.read_text())['expires_at'])
    assert code == 0 and f'{valid} h, until {out["expires_at"]}' in shown and expires.tzinfo is not None
    assert abs(expires - before - timedelta(hours=valid)) < timedelta(minutes=1)


@pytest.mark.parametrize('hours', ['0', '-1', '9', '4.5', 'x'])
def test_B06_no_other_validity_is_accepted(desk, hours):
    code, out, shown = desk('AUTHORIZE\n', f'--hours={hours}')
    assert code == 1 and 'hours' in out['message'] and shown == '' and not desk.output.exists()


@pytest.mark.parametrize('purpose', ['implementation', 'correction'])
def test_B08_the_command_authorizes_no_developer(desk, purpose):
    refused(desk, why='exact authorization', **{'--purpose': purpose})


@pytest.mark.parametrize('change, why', [
    ({'target': f'{REPO}#0'}, 'OWNER/REPO#PR'), ({'target': f'{REPO}#*'}, 'OWNER/REPO#PR'), ({'target': f'other/repo#{PR}'}, 'is not of'),
    ({'--purpose': 'nothing'}, 'unknown purpose'), ({'--profile': 'none'}, 'missing profile'),
    ({'--agent': 'a\x1b[2Kb'}, '--agent'), ({'--model': 'm\u202ex'}, '--model'), ({'--model': ' '}, '--model'),
    ({'--agent': f'{AGENT} '}, '--agent'), ({'--model': f' {MODEL}'}, '--model')])
def test_B05_what_is_not_a_review_of_this_project_is_refused_before_it_is_asked(desk, change, why):
    assert refused(desk, why=why, **change) == ''


def test_B05_a_purpose_whose_report_could_not_be_published_is_refused(desk, yard):
    config = json.loads((yard.path / 'profiles/p.json').read_text())['config']
    yard.with_config(operations={**config['operations'], 'contracts': []})
    refused(desk, why='no contract')


def test_B05_only_an_open_pr_with_its_revisions_is_authorized(desk, yard):
    yard.pull.state = 'CLOSED'
    refused(desk, why='not open')
    yard.pull.state, yard.pull.head = 'OPEN', 'abc'
    refused(desk, why='revisions')


def test_without_a_connection_to_publish_through_nothing_is_asked_nor_written(desk):
    """A-17 of 1.2.0 (#115): what could not be published from here is not authorized, and the reason is said."""
    def untrusted():
        raise TransportRefused('SSLCertVerificationError')
    desk.reach = untrusted
    assert refused(desk, why='not trusted by this Python') == ''
    desk.reach, Reached.closed = Reached, 0
    assert desk()[0] == 0 and Reached.closed == 1
    desk.output.unlink()
    desk.reach = None  # by default it asks the transport itself, which no test lets reach GitHub
    assert refused(desk, why='no connection to 127.0.0.1:1') == ''


def shown_until(terminal, text, seconds=60):
    """What the process shows on the terminal, up to ``text``."""
    seen, end = b'', time.monotonic() + seconds
    while text not in seen:
        assert select.select([terminal], [], [], max(0, end - time.monotonic()))[0], seen
        seen += os.read(terminal, 4096)
    return seen


# ``python -m sawe_orca.grants``, with a connection to GitHub that is simulated and no agent to ask of its models: the
# process is not of these tests.
MODULE = '''
import io, runpy
from sawe_orca import preflight, review_transport
review_transport.connect = io.BytesIO
preflight.model_readers = dict
runpy.run_module('sawe_orca.grants', run_name='__main__', alter_sys=True)
'''


@pytest.mark.parametrize('early, line, code', [('', 'AUTHORIZE\n', 0), ('', 'no\n', 1), ('AUTHORIZE\n', '\n', 1)],
                         ids=['authorized', 'given up', 'typed before the screen'])
def test_B05_the_module_runs_on_a_real_terminal(yard, early, line, code):
    """The process itself, on a pseudo-terminal, with a ``gh`` that answers what the yard would. R110-04: what was typed
    before the screen was shown authorizes nothing."""
    pull = yard.gh(['gh', 'pr', 'view', str(PR), '--repo', REPO, '--json', 'number,state,url,headRefOid,baseRefOid'])
    (yard.path / 'pull.json').write_text(pull if isinstance(pull, str) else json.dumps(pull))
    program = yard.path / 'bin/gh'
    program.parent.mkdir()
    program.write_text(f'#!{sys.executable}\nprint(open({str(yard.path / "pull.json")!r}).read())\n')
    program.chmod(0o755)
    output = yard.path / 'host/review.json'
    ours, theirs = pty.openpty()
    try:
        os.write(ours, early.encode())
        with subprocess.Popen(
                [sys.executable, '-c', MODULE, 'review', TARGET, '--profile', 'p', '--purpose', 'technical_review',
                 '--agent', AGENT, '--model', MODEL, '--output', str(output), '--config-dir', str(yard.path)],
                stdin=theirs, stderr=theirs, stdout=subprocess.PIPE, text=True,
                env={**os.environ, 'PATH': f'{program.parent}{os.pathsep}{os.environ["PATH"]}', 'PYTHONPATH': str(SRC)}) as process:
            try:
                assert H1.encode() in shown_until(ours, b'give up: ') and not output.exists()
                os.write(ours, line.encode())
                answer = process.communicate(timeout=60)[0]
            finally:
                process.kill()
    finally:
        os.close(ours)
        os.close(theirs)
    assert process.returncode == code and output.exists() == (code == 0), answer
    assert json.loads(answer)['status'] == ('written' if code == 0 else 'error')


def test_B05_a_terminal_that_cannot_be_asked_authorizes_nothing(desk, monkeypatch):
    def broken(*_):
        raise termios.error(25, 'not a typewriter')
    monkeypatch.setattr(grants.termios, 'tcflush', broken)
    refused(desk, why='cannot be asked')


def test_every_attestation_is_told_in_words():
    assert tuple(grants._ATTESTED) == ATTESTATIONS
