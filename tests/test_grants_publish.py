"""``python -m sawe_orca.grants publish`` (SEP-0004, E4): E4-01 to E4-16 of docs/specs/sep-0004/especificacao-e4.md.

One exact authorization for a review that is ready and whose own expired. Orca and GitHub are simulated: no worker is
launched and nothing reaches GitHub.
"""
import hashlib
import json
import os
import pty
import re
import sqlite3
import stat
import subprocess
import sys
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest

from acp_fixtures import BASE, H1, H3, PR
from sawe.authorization import parameters_digest
from sawe_orca import grants, publishing
from sawe_orca.github import GitHub, GitHubError
from sawe_orca.orca import Orca, OrcaError
from sawe_orca.review_transport import TransportRefused
from sawe_orca.runtime import ValidatorUnavailable
from test_dispatch_contracts_and_pilot import argv
from test_documents import needs_opa
from test_grants import SRC, Reached, Typed, one_review, shown_until, unflushed  # noqa: F401 - a fixture that is used by all
from test_managed import TARGET
from test_review_receipt import COMMITTED, told, written
from test_v080_frente_a import Scoped, denied, submitted

pytestmark = needs_opa
TEXT = written()
PAST = '2000-01-01T00:00:00Z'
SECRET = 'ghp_' + 'a' * 36


class Ready(Scoped):
    """A yard with a review that is ready, and whose authorization expired: ``op``, of ``dispatch_id``."""

    def __init__(self, path, capsys):
        super().__init__(path, capsys)
        self.grants(one_review())
        self.dispatch_id = submitted(self, *argv())
        self.op = self.operation(self.dispatch_id)['operation_id']
        self.text, self.output, self.reach = path / 'host/text.md', path / 'host/exact.json', Reached

    def ask(self, line='AUTHORIZE\n', *extra, body=TEXT, op=None, terminal=True, screen=True, before=lambda: None, state='state', **given):
        self.text.write_bytes(body if isinstance(body, bytes) else body.encode())
        seen, given = Typed(terminal=screen), {'validator': self.validate, **given}
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(sys, 'stdin', Typed(line, terminal, before))
            patch.setattr(sys, 'stderr', seen)
            code = grants.main(['publish', op or self.op, '--profile', 'p', '--body-file', str(self.text), '--output', str(self.output),
                                '--config-dir', str(self.path), '--state-dir', str(self.path / state), *extra],
                               orca=Orca(runner=self.orca), github=GitHub(runner=self.gh), reach=self.reach, **given)
        return code, json.loads(self.capsys.readouterr().out), seen.shown

    def recorded(self):
        """All that the journal says. Not its bytes: SQLite moves them from the ``-wal`` when a connection is closed, whoever wrote."""
        with closing(sqlite3.connect(self.path / 'state/journal.db')) as db:
            return list(db.iterdump())

    def refused(self, *args, why, asked=False, **kwargs):
        """Nothing written, recorded or sent; and nothing shown, unless it was given up at the question."""
        before = self.recorded()
        code, out, shown = self.ask(*args, **kwargs)
        assert code == 1 and out['status'] == 'error' and why in out['message'], out
        assert not self.output.exists() and self.recorded() == before and self.posted == [] and bool(shown) is asked
        return out['message']

    def granted(self, **kwargs):
        code, out, _ = self.ask(**kwargs)
        assert code == 0, out
        grant = json.loads(self.output.read_text())
        self.output.unlink()
        return grant

    def edit(self, sql, *values):
        with closing(sqlite3.connect(self.path / 'state/journal.db')) as db, db:
            db.execute(sql, values)


@pytest.fixture
def ready(tmp_path, capsys):
    return Ready(tmp_path, capsys)


# What it is for: E4-02 to E4-04, E4-06 --------------------------------------------------------------------------------

@pytest.mark.parametrize('tracked', [False, True], ids=['submitted', 'worker_completed'])
def test_e4_03_a_review_whose_authorization_expired_leaves_through_sawe(ready, tracked):
    if tracked:
        assert ready.ends(ready.dispatch_id)['state'] == 'worker_completed'
    code, out = ready.publish_with(ready.dispatch_id, TEXT, one_review(expires_at=PAST))
    assert code == 2 and 'UNAUTHORIZED_PUBLICATION' in out['reasons'] and ready.posted == []
    before = ready.recorded()
    code, out, shown = ready.ask()
    assert code == 0 and ready.recorded() == before and ready.posted == []  # E4-10
    grant = json.loads(ready.output.read_text())
    code, answer = ready.publish_with(ready.dispatch_id, TEXT, grant)
    assert code == 0 and answer['receipt']['outcome'] == 'answered' and [p['body'] for _, p in ready.posted] == [TEXT]
    assert told(ready.ends(ready.dispatch_id)) == COMMITTED
    assert ready.publish_with(ready.dispatch_id, TEXT, grant)[0] == 2 and len(ready.posted) == 1


def test_e4_02_e4_13_the_grant_is_all_and_only_what_was_shown(ready):
    now = datetime.now(timezone.utc)
    code, out, shown = ready.ask('AUTHORIZE\n', '--hours', '2')
    grant, operation = json.loads(ready.output.read_text()), ready.operation(ready.dispatch_id)
    asked = publishing.material(operation, json.loads(operation['expectation']), TEXT)
    assert all(value in shown for value in grant['configuration'].values())
    assert set(grant.pop('configuration')) == {'schema', 'bindings', 'policy', 'implementation', 'profile'}  # C3g
    assert grant == {'approved': True, 'authority_id': out['authority_id'], 'expires_at': out['expires_at'], 'profile': 'p',
                     'target': TARGET, 'capabilities': ['publish_review'], 'parameters_digest': parameters_digest(asked)}
    assert re.fullmatch('publish-[0-9a-f]{32}', grant['authority_id'])
    assert abs(datetime.fromisoformat(grant['expires_at']) - now - timedelta(hours=2)) < timedelta(minutes=1)
    assert out == {'status': 'written', 'authorization': str(ready.output), 'authority_id': grant['authority_id'], 'operation': ready.op,
                   'target': TARGET, 'head': H1, 'base': BASE, 'version': hashlib.sha256(TEXT.encode()).hexdigest(),
                   'expires_at': grant['expires_at']}
    summary = shown.rpartition('  | ')[2]  # E4-08: after the last line of the text
    for seen in (TARGET, H1, BASE, ready.op, 'dispatched by SAWE', 'technical-review', out['version'], f'{len(TEXT.encode())} bytes',
                 '2 h', out['expires_at'], str(ready.output), 'AUTHORIZE'):
        assert seen in summary, seen
    ready.output.unlink()
    assert ready.granted()['authority_id'] != grant['authority_id']


def test_e4_04_it_publishes_no_other_text_nor_by_another_operation(ready):
    grant = ready.granted()
    for other in (TEXT + ' ', TEXT.replace('\n', '\r\n'), written()):
        code, out = ready.publish_with(ready.dispatch_id, other, grant)
        assert code == 2 and 'UNAUTHORIZED_PUBLICATION' in out['reasons'], out
    dispatch = ready.host.dispatch(1, 'reviewer')
    ready.run('operation', 'register', TARGET, '--profile', 'p', '--dispatch', dispatch, '--purpose', 'technical_review')
    assert 'UNAUTHORIZED_PUBLICATION' in ready.publish_with(dispatch, TEXT, grant)[1]['reasons']
    assert ready.posted == []


def test_e4_04_it_dispatches_nothing(ready):
    ready.grants(ready.granted())
    started = len(ready.started)
    denied(ready, *argv())
    ready.edit("update operations set state = 'failed'")  # so that nothing but the authorization is lacking
    denied(ready, *argv(**{'--supersedes': ready.op}))
    assert len(ready.started) == started


def test_e4_06_a_call_that_may_have_been_made_is_never_authorized_again(ready):
    grant = ready.granted()

    def lost():
        raise TimeoutError
    ready.after_post = lost
    code, out = ready.publish_with(ready.dispatch_id, TEXT, grant)
    assert out['receipt']['outcome'] == 'unresolved' and len(ready.posted) == 1
    code, out, shown = ready.ask()
    assert code == 1 and 'already made its call, or may have' in out['message'] and 'operation track' in out['message'], out
    assert not ready.output.exists() and shown == '' and len(ready.posted) == 1


def test_e4_06_one_that_is_known_not_to_have_been_sent_may_be(ready, monkeypatch):
    grant, real, asked = ready.granted(), publishing.Publishing._still, []
    monkeypatch.setattr(publishing.Publishing, '_still', lambda self: not asked.append(1) and len(asked) < 2)
    code, out = ready.publish_with(ready.dispatch_id, TEXT, grant)
    assert (out['outcome'], out['reason']) == ('not_sent', 'authorization_expired') and ready.posted == []
    monkeypatch.setattr(publishing.Publishing, '_still', real)
    code, out = ready.publish_with(ready.dispatch_id, TEXT, ready.granted())
    assert code == 0 and len(ready.posted) == 1


# What is refused before it is asked: E4-05, E4-11, E4-13 ---------------------------------------------------------------

@pytest.mark.parametrize('body, why', [
    ('not a report', 'report_admissible'), (written('architectural-review'), 'report_admissible'), (written(head=H3), 'report_admissible'),
    (TEXT + TEXT, 'report_admissible'), (' \n', 'is empty'), (b'\xff', 'is not UTF-8')],
    ids=['none', 'type', 'revision', 'two', 'empty', 'not UTF-8'])
def test_e4_05_a_text_that_would_not_be_published(ready, body, why):
    ready.refused(body=body, why=why)


def test_e4_05_a_text_that_is_not_a_file(ready):
    ready.refused('AUTHORIZE\n', '--body-file', str(ready.path), why='not a regular file')


@pytest.mark.parametrize('change', [{'head': H3}, {'base': H3}, {'state': 'CLOSED'}], ids=str)
def test_e4_05_a_pr_that_is_not_the_one_reviewed(ready, change):
    for name, value in change.items():
        setattr(ready.pull, name, value)
    assert ready.refused(why='snapshot_current') == 'it could not be published now: snapshot_current'


@pytest.mark.parametrize('state, liveness', [('failed', 'exited'), ('cancelled', 'exited'), ('succeeded', 'unverifiable')])
def test_e4_05_a_worker_that_did_not_end_well(ready, state, liveness):
    ready.host.finish(ready.dispatch_id, state, liveness)
    assert ready.refused(why='execution_publishable') == 'it could not be published now: execution_publishable'


def test_e4_05_a_worker_that_is_not_the_one_of_the_operation(ready):
    ready.host.workers[ready.dispatch_id]['dispatch']['runId'] = 'run_other'
    ready.refused(why='execution_verified')


@pytest.mark.parametrize('state', ['failed', 'abandoned', 'committed'])
def test_e4_05_an_operation_that_is_over(ready, state):
    ready.edit('update operations set state = ?', state)
    assert ready.refused(why='operation_open') == 'it could not be published now: operation_open'


@pytest.mark.parametrize('column, value', [('domain', 'another'), ('profile', 'q'), ('executor', 'another')])
def test_e4_05_an_operation_of_somebody_else(ready, column, value):
    ready.edit(f'update operations set {column} = ?', value)
    ready.refused(why='is not an operation of Orca of profile p')


def test_e4_05_an_operation_that_asks_for_no_review(ready):
    ready.refused(op='op_none', why='unknown operation')
    expected = json.loads(ready.operation(ready.dispatch_id)['expectation'])
    ready.edit('update operations set expectation = ?', json.dumps({k: v for k, v in expected.items() if k != 'contract'}))
    ready.refused(why='has no contract to publish a report')


def test_e4_05_a_domain_that_does_not_publish(ready):
    path = ready.path / 'domains/d/domain.json'
    domain = json.loads(path.read_text())
    del domain['capabilities']['publish_review']
    path.write_text(json.dumps(domain))
    ready.refused(why='does not declare publish_review')


def test_e4_05_without_a_connection_nothing_is_asked(ready):
    def none():
        raise TransportRefused('no connection to 127.0.0.1:1')
    ready.reach = none
    ready.refused(why='could not be published from here: no connection to 127.0.0.1:1')


def test_e4_10_a_journal_that_is_not_there_is_not_made(ready):
    ready.refused(state='none', why='the journal could not be read: there is none')
    assert not (ready.path / 'none').exists()


@pytest.mark.parametrize('source, error, lacking', [('orca', OrcaError, 'execution_publishable'), ('gh', GitHubError, 'snapshot_current')])
def test_e4_13_what_another_program_says_of_a_failure_is_filtered(ready, monkeypatch, source, error, lacking):
    def fails(*_, **__):
        raise error(f'failed with {SECRET}\nand more')
    monkeypatch.setattr(ready, source, fails)
    said = ready.refused(why=lacking)
    assert 'failed with ***' in said and SECRET not in said and '\n' not in said


def test_e4_11_without_who_validates_it_says_so(ready):
    said = ready.refused(validator=None, why='report_admissible')
    assert 'nobody validated the report (acp_validator: not_configured)' in said

    def broken(report):
        raise ValidatorUnavailable(f'ACP validator did not run: {SECRET}')
    said = ready.refused(validator=broken, why='report_admissible')
    assert 'acp_validator: unavailable, ACP validator did not run: ***' in said and SECRET not in said
    said = ready.refused(validator=lambda report: False, why='report_admissible')
    assert 'acp_validator' not in said  # it was judged, and is not one


def test_e4_11_the_validator_of_the_profile_is_the_default(ready):
    script = ready.path / 'validate.py'
    script.write_text('import sys\nsys.exit(0)\n')
    ready.with_config(acp_validator=str(script))
    ready.granted(validator=None)
    script.write_text('import sys\nsys.exit(1)\n')
    ready.refused(validator=None, why='report_admissible')


# The screen and the word: E4-01, E4-08, E4-09, E4-12, E4-14 ------------------------------------------------------------

def test_e4_08_the_whole_text_is_shown_and_nothing_of_it_is_obeyed(ready):
    body = TEXT + '\nção 你好\tfim\x1b[2J\x1b[H \u202e oculto\r sobrescreve\n' + 'x' * 5000 + '\n' * 3 + 'última'
    code, out, shown = ready.ask(body=body)
    assert code == 0 and all(c == '\n' or c.isprintable() for c in shown)
    lines = [line[4:] for line in shown.split('\n') if line.startswith('  | ')]
    assert len(lines) == len(body.split('\n')) and lines[-1] == 'última' and 'x' * 5000 in lines
    assert 'ção 你好\\tfim\\x1b[2J\\x1b[H \\u202e oculto\\r sobrescreve' in lines
    assert out['version'] == hashlib.sha256(body.encode()).hexdigest()  # E4-09: of the text, and not of what is seen


def test_e4_09_the_text_is_read_once(ready):
    grant = ready.granted(before=lambda: ready.text.write_text('another'))
    code, out = ready.publish_with(ready.dispatch_id, TEXT, grant)
    assert code == 0 and [p['body'] for _, p in ready.posted] == [TEXT]


def test_e4_09_the_ends_of_its_lines_are_kept(ready):
    body = TEXT + '\r\nfim\r\n'
    code, out = ready.publish_with(ready.dispatch_id, body, ready.granted(body=body))
    assert code == 0 and [p['body'] for _, p in ready.posted] == [body]


@pytest.mark.parametrize('line', ['', '\n', 'sim\n', 'authorize\n', 'AUTHORIZE all\n', 'AUTORIZO\n'])
def test_e4_12_nothing_is_written_unless_the_word_is_typed(ready, line):
    ready.refused(line, why='not authorized', asked=True)


@pytest.mark.parametrize('streams', [{'terminal': False}, {'screen': False}], ids=str)
def test_e4_12_without_a_terminal_nobody_authorizes(ready, streams):
    ready.refused(why='on a terminal', **streams)


@pytest.mark.parametrize('extra', [('--hours', '0'), ('--hours', '9'), ('--body', 'x'), ('--authorization', 'x')], ids=str)
def test_e4_01_no_other_option_or_validity(ready, extra):
    ready.refused('AUTHORIZE\n', *extra, why='')


def test_e4_12_the_file_is_new_and_private(ready):
    ready.ask()
    assert stat.S_IMODE(ready.output.stat().st_mode) == 0o600
    kept = ready.output.read_bytes()
    code, out, shown = ready.ask()
    assert code == 1 and 'already exists' in out['message'] and shown == '' and ready.output.read_bytes() == kept
    ready.output.unlink()
    code, out, _ = ready.ask(before=lambda: ready.output.write_text('mine'))
    assert code == 1 and 'already exists' in out['message'] and ready.output.read_text() == 'mine'


def test_e4_14_one_that_sawe_did_not_dispatch_is_told_so(ready):
    dispatch = ready.host.dispatch(1, 'reviewer')
    ready.run('operation', 'register', TARGET, '--profile', 'p', '--dispatch', dispatch, '--purpose', 'technical_review')
    code, out, shown = ready.ask(op=ready.operation(dispatch)['operation_id'])
    assert code == 0 and 'started outside SAWE, and registered' in shown and 'dispatched by SAWE' not in shown
    assert ready.publish_with(dispatch, TEXT, json.loads(ready.output.read_text()))[0] == 0


MODULE = '''
import io, json, runpy, sys
sys.path.insert(0, sys.argv.pop(1))
from sawe_orca import publishing, review_transport
review_transport.connect = io.BytesIO
answers = json.loads(open(sys.argv.pop(1)).read())
publishing.Publishing.judged = lambda self, action: (answers['facts'], answers['intent'], [])
runpy.run_module('sawe_orca.grants', run_name='__main__', alter_sys=True)
'''


@pytest.mark.parametrize('early, line, code', [('', 'AUTHORIZE\n', 0), ('', 'no\n', 1), ('AUTHORIZE\n', '\n', 1)],
                         ids=['authorized', 'given up', 'typed before the screen'])
def test_e4_12_the_module_runs_on_a_real_terminal(ready, early, line, code):
    """The process itself, on a pseudo-terminal, with what Orca and GitHub would answer already judged."""
    ready.text.write_text(TEXT)
    facts = dict.fromkeys(('authorized', 'operation_open', 'contract_supported', 'publisher_in_scope', 'execution_verified',
                           'execution_publishable', 'snapshot_current', 'report_admissible', 'publisher_reachable'), True)
    answers = ready.path / 'answers.json'
    answers.write_text(json.dumps({'facts': {**facts, 'authorized_scoped': False, 'execution_running': True, 'already_called': False},
                                   'intent': {'report': 'r', 'report_type': 'technical-review'}}))
    ours, theirs = pty.openpty()
    try:
        os.write(ours, early.encode())
        with subprocess.Popen(
                [sys.executable, '-c', MODULE, str(SRC), str(answers), 'publish', ready.op, '--profile', 'p', '--body-file', str(ready.text),
                 '--output', str(ready.output), '--config-dir', str(ready.path), '--state-dir', str(ready.path / 'state')],
                stdin=theirs, stderr=theirs, stdout=subprocess.PIPE, text=True) as process:
            try:
                assert H1.encode() in shown_until(ours, b'give up: ') and not ready.output.exists()
                os.write(ours, line.encode())
                answer = process.communicate(timeout=60)[0]
            finally:
                process.kill()
    finally:
        os.close(ours)
        os.close(theirs)
    assert process.returncode == code and ready.output.exists() == (code == 0), answer


# One judgement: E4-07 --------------------------------------------------------------------------------------------------

FACTS = ('operation_open', 'contract_supported', 'publisher_in_scope', 'execution_verified', 'execution_publishable',
         'snapshot_current', 'report_admissible', 'publisher_reachable')


@pytest.mark.parametrize('lacking', [*FACTS, 'authorized'])
def test_e4_07_the_command_and_the_publication_ask_for_the_same(ready, monkeypatch, lacking):
    grant, real = ready.granted(), publishing.Publishing._examined

    def one_less(self, action):
        facts, intent, notes = real(self, action)
        return {**facts, lacking: False}, intent, notes
    monkeypatch.setattr(publishing.Publishing, '_examined', one_less)
    assert ready.refused(why=lacking) == f'it could not be published now: {lacking}'
    monkeypatch.setattr(publishing.Publishing, '_observe', lambda self, action: real(self, action)[0])  # past the policy
    code, out = ready.publish_with(ready.dispatch_id, TEXT, grant)
    assert code == 1 and f'not published: {lacking}' in out['message'] and ready.posted == []


def test_e4_07_what_is_no_condition_is_not_lacking():
    facts = {**dict.fromkeys(FACTS, True), 'authorized': True, 'authorized_scoped': False, 'execution_running': False, 'already_called': False}
    assert publishing.missing(facts) == []
    assert publishing.missing({**facts, 'authorized': False, 'authorized_scoped': True}) == []
    assert publishing.missing(dict.fromkeys(facts, False)) == sorted([*FACTS, 'authorized'])
