"""The host of the R21 pilot, end to end: ``pilot_main`` -> the real ``sawe.cli.main`` -> ``Context.perform`` -> OPA ->
``Publishing`` -> ``ReviewPublisher`` -> ``ReviewTransport``, with a simulated GitHub and no network.

Nothing here replaces ``sawe.cli.main``: every publication and every refusal of the policy is the one of the real
command line, over the policy of the fixture pilot profile.
"""
import hashlib
import json
import shutil
from pathlib import Path

import pytest

from acp_fixtures import H3, REPO
from sawe_orca import cli as default_cli, publishing
from sawe_orca.review_pilot import ReviewPilotExtension, pilot_main, pilot_runtime
from sawe_orca.runtime import OrcaRuntime
from test_documents import needs_opa
from test_managed import TARGET
from test_review_pilot import SECRET, TOKEN, Wire
from test_review_receipt import COMMITTED, Press, told, written

POLICY = Path(__file__).parent / 'fixtures/domains/orca-pilot/policies/guard.rego'
PUBLISH = (publishing.ADAPTER, publishing.CAPABILITY)


class Host:
    """A trusted host of the operator: its own configuration, journal and authorization, beside a press."""

    def __init__(self, press, path):
        self.press, self.dir = press, path / 'host'
        self.dir.mkdir()
        self.authorization, self.body = self.dir / 'authorization.json', self.dir / 'review.md'
        domain = press.path / 'domains/d'  # the profile's domain, with the policy of the pilot profile
        shutil.copy(POLICY, domain / 'guard.rego')
        (domain / 'domain.json').write_text(json.dumps({
            'schema_version': 1, 'name': 'd', 'policy': {'file': 'guard.rego', 'query': 'data.sawe.pilot.decision'},
            'capabilities': {'dispatch_developer': {'adapter': 'orca'}, 'publish_review': {'adapter': 'github'}}}))
        self.wire = Wire(press)

    def ready(self, number=1, **change):
        """An operation that may publish, its text in the host's file, and a human's authorization for it."""
        dispatch, body = self.press.starts(number), written()
        self.body.write_text(body, encoding='utf-8')
        self.authorize(dispatch, body, **change)
        return dispatch, body

    def authorize(self, dispatch, body, **change):
        self.authorization.write_text(json.dumps(self.press.authorization(dispatch, body, **change)))

    def operation(self, dispatch):
        return self.press.operation(dispatch)['operation_id']

    def run(self, *argv, repository=REPO, credential=lambda: TOKEN, wire=None):
        self.wire = wire or Wire(self.press)
        runtime = pilot_runtime(repository, credential, **self.press.transports(), validator=self.press.validate,
                                runtimes={}, send=self.wire)
        code = pilot_main(list(argv), config_dir=self.press.path, state_dir=self.press.path / 'state',
                          authorization=self.authorization, profile='p', repository=repository, credential=credential,
                          runtime=runtime)
        captured = self.press.capsys.readouterr()
        return code, json.loads(captured.out), captured

    def publish(self, dispatch, *extra, live=True, **kwargs):
        return self.run(TARGET, '--operation', self.operation(dispatch), '--body-file', str(self.body),
                        *(['--live'] if live else []), *extra, **kwargs)

    def calls(self, dispatch):
        return self.press.journal.calls(self.operation(dispatch))


@pytest.fixture
def host(tmp_path, capsys):
    return Host(Press(tmp_path, capsys), tmp_path)


def journal_bytes(host):
    return hashlib.sha256((host.press.path / 'state/journal.db').read_bytes()).hexdigest()


# 1. observing ---------------------------------------------------------------------------------------

@needs_opa
def test_without_live_it_observes_and_reserves_nothing(host):
    dispatch, _ = host.ready()
    code, out, _ = host.publish(dispatch, live=False)
    assert (code, out) == (0, {'status': 'observed', 'allowed': True})
    assert host.press.posted == host.wire.sent == [] and host.calls(dispatch) == []


# 2. publishing ---------------------------------------------------------------------------------------

@needs_opa
@pytest.mark.parametrize('by', ['operation_id', 'dispatch_id'])
def test_a_valid_publication_posts_one_comment_and_track_concludes(host, by):
    dispatch, _ = host.ready()
    asked = host.operation(dispatch) if by == 'operation_id' else dispatch
    code, out, captured = host.run(TARGET, '--operation', asked, '--body-file', str(host.body), '--live')
    assert code == 0 and out['status'] == 'submitted' and out['receipt']['outcome'] == 'answered'
    assert len(host.press.posted) == len(host.wire.sent) == 1 and host.wire.sent[0][3]['event'] == 'COMMENT'
    call, = host.calls(dispatch)
    assert call['answer']['publisher'] == 'github-review@1'
    assert TOKEN not in captured.out + captured.err and TOKEN.encode() not in (host.press.path / 'state/journal.db').read_bytes()
    assert told(host.press.ends(dispatch)) == COMMITTED


# 3. what the host fixes cannot come from argv -----------------------------------------------------------

@pytest.mark.parametrize('extra', [
    ['--authorization', 'x.json'], ['--authorization=x.json'], ['--config', 'x.json'], ['--config=x.json'],
    ['--config-dir', 'x'], ['--config-dir=x'], ['--state-dir', 'x'], ['--state-dir=x'], ['--profile', 'q'],
    ['--profile=q'], ['--', '--state-dir', 'x'], ['--'], ['--help'], ['--capability', 'dispatch_developer']])
def test_an_option_the_host_fixes_or_does_not_know_is_refused_before_the_cli(host, extra):
    dispatch, _ = host.ready()
    before = journal_bytes(host)
    code, out, _ = host.publish(dispatch, *extra)
    assert (code, out['type']) == (1, 'Refused')
    assert host.press.posted == host.wire.sent == [] and host.calls(dispatch) == [] and journal_bytes(host) == before


@pytest.mark.parametrize('argv', [
    lambda h, op: ['--oper', op, '--body-file', str(h.body), TARGET],                       # abbreviated
    lambda h, op: [TARGET, '--operation', op, '--body', str(h.body)],
    lambda h, op: ['dispatch', TARGET, '--operation', op, '--body-file', str(h.body)],      # another command
    lambda h, op: ['dispatch', '--operation', op, '--body-file', str(h.body)],
    lambda h, op: ['operation', 'close', op, '--operation', op, '--body-file', str(h.body)],
    lambda h, op: ['-o/r#1', '--operation', op, '--body-file', str(h.body)],                # a target that is an option
    lambda h, op: [f'{REPO}', '--operation', op, '--body-file', str(h.body)],                # not a pull request
    lambda h, op: [TARGET, '--operation', '--live', '--body-file', str(h.body)],
    lambda h, op: [TARGET, '--body-file', str(h.body)]])                                     # no operation
def test_any_other_invocation_is_refused_before_the_cli(host, argv):
    dispatch, _ = host.ready()
    before = journal_bytes(host)
    code, out, _ = host.run(*argv(host, host.operation(dispatch)))
    assert (code, out['type']) == (1, 'Refused')
    assert host.press.posted == [] and host.calls(dispatch) == [] and journal_bytes(host) == before


# 4. what the worker could leave where it runs ----------------------------------------------------------

@needs_opa
def test_files_the_worker_leaves_in_its_directory_are_never_read(host, tmp_path, monkeypatch):
    dispatch, body = host.ready()
    worktree = tmp_path / 'worktree'
    worktree.mkdir()
    (worktree / 'pilot.json').write_text(json.dumps(host.press.authorization(dispatch, body, authority_id='worker')))
    (worktree / 'journal.db').write_bytes(b'forged')
    (worktree / 'state').mkdir()
    (worktree / 'state/journal.db').write_bytes(b'forged')
    monkeypatch.chdir(worktree)
    host.authorization.unlink()  # the host has issued nothing: nothing the worker wrote takes its place
    code, out, _ = host.publish(dispatch)
    assert (code, out) == (2, {'status': 'denied', 'reasons': ['UNAUTHORIZED_PUBLICATION']}) and host.press.posted == []
    host.authorize(dispatch, body)
    code, out, _ = host.publish(dispatch)
    assert code == 0 and out['receipt']['outcome'] == 'answered' and len(host.calls(dispatch)) == 1
    assert (worktree / 'journal.db').read_bytes() == (worktree / 'state/journal.db').read_bytes() == b'forged'
    assert json.loads((worktree / 'pilot.json').read_text())['authority_id'] == 'worker'


# 5. the text ------------------------------------------------------------------------------------------

@pytest.mark.parametrize('made', [
    lambda path: path.unlink(), lambda path: (path.unlink(), path.mkdir()), lambda path: path.write_text(''),
    lambda path: path.write_text(' \n\t'), lambda path: path.write_bytes(b'\xff\xfe not utf-8')])
def test_a_text_that_is_not_one_is_refused_before_anything_is_evaluated(host, made):
    dispatch, _ = host.ready()
    made(host.body)
    code, out, _ = host.publish(dispatch)
    assert (code, out['status'], out['type']) == (1, 'error', 'ValueError')
    assert host.press.posted == [] and host.calls(dispatch) == []


@needs_opa
def test_a_text_changed_by_one_byte_is_not_the_one_authorized(host):
    dispatch, body = host.ready()
    i = body.index('technical-review') if 'technical-review' in body else len(body) // 2
    host.body.write_text(body[:i] + ('X' if body[i] != 'X' else 'Y') + body[i + 1:], encoding='utf-8')
    code, out, _ = host.publish(dispatch)
    assert code == 2 and out['status'] == 'denied' and 'UNAUTHORIZED_PUBLICATION' in out['reasons']
    assert host.press.posted == [] and host.calls(dispatch) == []


# 6. the credential ------------------------------------------------------------------------------------

def failing():
    raise RuntimeError(SECRET)


@pytest.mark.parametrize('credential', [lambda: None, lambda: '', lambda: 'a b', lambda: 'two\nlines', lambda: 'x' * 5000,
                                        lambda: SECRET + '\n', failing])
def test_without_a_usable_credential_nothing_starts_and_nothing_is_said_of_it(host, credential):
    dispatch, _ = host.ready()
    before = journal_bytes(host)
    code, out, captured = host.publish(dispatch, credential=credential)
    assert (code, out['type'], out['message']) == (1, 'TransportRefused', 'no usable credential')
    assert SECRET not in captured.out + captured.err
    assert host.press.posted == host.wire.sent == [] and host.calls(dispatch) == [] and journal_bytes(host) == before


# 7. what is composed ------------------------------------------------------------------------------------

def test_the_pilot_runtime_publishes_and_dispatches_nothing():
    runtime = pilot_runtime(REPO, lambda: TOKEN, send=Wire(answer=(201, b'{}')))
    assert set(runtime.capabilities) == {PUBLISH}
    assert set(OrcaRuntime().capabilities) == {('orca', 'dispatch_developer')}
    assert ReviewPilotExtension.namespace == 'review' and ReviewPilotExtension.domain == runtime.domain


def test_the_default_command_line_has_no_review_command_and_no_publisher(capsys):
    with pytest.raises(SystemExit) as exited:
        default_cli.main(['review', 'publish', TARGET, '--profile', 'p', '--operation', 'x', '--body-file', 'f'])
    assert exited.value.code == 2 and 'invalid choice' in capsys.readouterr().err
    source = Path(default_cli.__file__).read_text()
    assert 'review_pilot' not in source and 'publisher' not in source and 'extensions' not in source


# 8. the policy of the profile, through the command line ----------------------------------------------------

@needs_opa
@pytest.mark.parametrize('change, reasons', [
    ({'expires_at': '2000-01-01T00:00:00Z'}, ['UNAUTHORIZED_PUBLICATION']),
    ({'profile': 'q'}, ['UNAUTHORIZED_PUBLICATION']),
    ({'target': f'{REPO}#1'}, ['UNAUTHORIZED_PUBLICATION']),
    ({'approved': False}, ['UNAUTHORIZED_PUBLICATION'])])
def test_an_authorization_that_is_not_for_this_publication_is_denied(host, change, reasons):
    dispatch, _ = host.ready(**change)
    code, out, _ = host.publish(dispatch)
    assert (code, out) == (2, {'status': 'denied', 'reasons': reasons})
    assert host.press.posted == [] and host.calls(dispatch) == []


@needs_opa
def test_a_publisher_of_another_repository_is_denied(host):
    dispatch, _ = host.ready()
    code, out, _ = host.publish(dispatch, repository='other/repo')
    assert (code, out) == (2, {'status': 'denied', 'reasons': ['PUBLISHER_OUT_OF_SCOPE']})
    assert host.press.posted == [] and host.calls(dispatch) == []


@needs_opa
def test_a_pull_request_that_moved_on_is_denied(host):
    dispatch, _ = host.ready()
    host.press.pull.head = H3
    code, out, _ = host.publish(dispatch)
    assert code == 2 and 'SNAPSHOT_NOT_CURRENT' in out['reasons']
    assert host.press.posted == [] and host.calls(dispatch) == []


# 9. once called -----------------------------------------------------------------------------------------

@needs_opa
def test_once_published_it_is_not_asked_again(host):
    dispatch, _ = host.ready()
    assert host.publish(dispatch)[0] == 0
    code, out, _ = host.publish(dispatch)
    assert (code, out) == (2, {'status': 'denied', 'reasons': ['ALREADY_CALLED']}) and host.wire.sent == []
    assert len(host.press.posted) == 1


@needs_opa
def test_an_answer_that_did_not_come_is_not_asked_again(host):
    dispatch, _ = host.ready()

    def late():
        raise TimeoutError
    host.press.after_post = late
    code, out, _ = host.publish(dispatch)
    assert code == 0 and out['receipt']['outcome'] == 'unresolved' and out['receipt']['doubts'] == ['TransportFailed: TimeoutError']
    host.press.after_post = lambda: None
    code, out, _ = host.publish(dispatch)
    assert (code, out) == (2, {'status': 'denied', 'reasons': ['ALREADY_CALLED']}) and host.wire.sent == []
    assert len(host.press.posted) == 1
    assert told(host.press.ends(dispatch))[:2] == ('worker_completed', 'unproven')
