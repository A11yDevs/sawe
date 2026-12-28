"""The pilot of R21: a REST transport that only comments, and the policy of a pilot profile for ``publish_review``.

Every request goes to a simulated GitHub: ``press.post`` keeps what was published, and ``sent`` each request the
transport made. Nothing here reaches a network, and the default composition publishes nothing.
"""
import json
import shutil
import socket
import ssl
import subprocess
import threading
import time
from datetime import datetime, timezone
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from acp_fixtures import H3, PR, REPO
from sawe.authorization import parameters_digest
from sawe.journal import Journal, JournalError
from sawe.opa import OPA
from sawe_dev.effect_verification import reviews
from sawe.rules import RuleError
from sawe_orca import cli, publishing, review_transport
from sawe_orca.review_transport import TransportFailed, TransportRefused, ReviewTransport
from sawe_orca.runtime import OrcaRuntime
from orca_fixtures import needs_opa
from test_review_receipt import COMMITTED, Press, Says, leaf, told, written

POLICY = Path(__file__).parent / 'fixtures/domains/orca-pilot/policies/guard.rego'
TOKEN = 'ghs_SIMULATED_never_real_0123456789'
PATH = f'repos/{REPO}/pulls/{PR}/reviews'
GOOD = {'commit_id': 'a' * 40, 'event': 'COMMENT', 'body': 'A review.'}


class Wire:
    """The network as the transport sees it: each request, and what the simulated GitHub answers."""

    def __init__(self, press=None, answer=None):
        self.press, self.answer, self.sent = press, answer, []

    def __call__(self, method, url, headers, body, timeout):
        self.sent.append((method, url, dict(headers), json.loads(body), timeout))
        if self.answer is not None:
            return self.answer() if callable(self.answer) else self.answer
        told = self.press.post(url.removeprefix(review_transport.API + '/'), json.loads(body))
        return 201, json.dumps(told).encode()


def transport(wire, repository=REPO, credential=lambda: TOKEN):
    return ReviewTransport(repository, credential, send=wire)


# --- the transport, alone ---------------------------------------------------------------------

@pytest.mark.parametrize('path, payload', [
    (f'repos/other/repo/pulls/{PR}/reviews', GOOD),                               # another repository
    (f'repos/{REPO}/issues/{PR}/comments', GOOD),                                  # another endpoint
    (f'repos/{REPO}/pulls/{PR}/reviews/1/events', GOOD),
    (f'repos/{REPO}/pulls/0/reviews', GOOD),
    (PATH, {**GOOD, 'event': 'APPROVE'}), (PATH, {**GOOD, 'event': 'REQUEST_CHANGES'}), (PATH, {**GOOD, 'event': None}),
    (PATH, {**GOOD, 'comments': []}),                                                # something else asked of GitHub
    (PATH, {k: v for k, v in GOOD.items() if k != 'commit_id'}),                    # a field missing
    (PATH, {**GOOD, 'commit_id': 'abc'}), (PATH, {**GOOD, 'body': ''}), (PATH, None)])
def test_anything_but_one_comment_on_the_bound_repository_is_not_sent(path, payload):
    wire = Wire(answer=(201, b'{}'))
    with pytest.raises(TransportRefused):
        transport(wire)(path, payload)
    assert wire.sent == []


@pytest.mark.parametrize('credential', [None, '', 'two\nlines', 'a b', 'x' * 5000])
def test_without_a_usable_credential_nothing_is_sent(credential):
    wire = Wire(answer=(201, b'{}'))
    with pytest.raises(TransportRefused) as refused:
        transport(wire, credential=lambda: credential)(PATH, GOOD)
    assert wire.sent == []
    assert not credential or credential not in str(refused.value)


def test_one_request_with_what_is_asked_and_the_credential_of_the_host():
    wire = Wire(answer=(201, b'{"id": 7}'))
    assert transport(wire)(PATH, GOOD) == {'id': 7}
    (method, url, headers, body, timeout), = wire.sent
    assert (method, url, body) == ('POST', f'https://api.github.com/{PATH}', GOOD)
    assert headers['Authorization'] == f'Bearer {TOKEN}' and headers['X-GitHub-Api-Version'] == review_transport.VERSION
    assert timeout == 30.0


@pytest.mark.parametrize('answer', [(422, b'{"message": "x"}'), (500, b''), (201, b'not json'), (201, b'[1]'), (302, b'')])
def test_an_answer_that_does_not_say_what_was_made_is_a_failure_and_is_not_retried(answer):
    wire = Wire(answer=answer)
    with pytest.raises(TransportFailed) as failed:
        transport(wire)(PATH, GOOD)
    assert len(wire.sent) == 1 and TOKEN not in str(failed.value)


SECRET = 'SYNTHETIC-SECRET-MARKER-7f3a9c'  # never a real one


def shown(exc):
    """Everything an exception would show of itself: message, representation, cause, context and traceback."""
    return ''.join(traceback.format_exception(exc)) + repr(exc) + repr(exc.args) + repr(vars(exc))


@pytest.mark.parametrize('error', [RuntimeError(SECRET), ValueError(f'token {SECRET} expired'), OSError(2, SECRET),
                                   KeyError(SECRET)])
def test_a_credential_that_fails_sends_nothing_and_says_nothing_of_it(error):
    def credential():
        raise error
    wire = Wire(answer=(201, b'{}'))
    with pytest.raises(TransportRefused) as refused:
        transport(wire, credential=credential)(PATH, GOOD)
    assert wire.sent == [] and SECRET not in shown(refused.value)
    assert refused.value.__cause__ is None and refused.value.__context__ is None


@pytest.mark.parametrize('error', [RuntimeError(SECRET), ConnectionResetError(SECRET), TransportFailed(SECRET),
                                   TransportRefused(SECRET), TimeoutError(f'Authorization: Bearer {SECRET}')])
def test_a_send_that_fails_is_a_failure_that_says_its_kind_only(error):
    def send(*request):
        sent.append(request)
        raise error
    sent = []
    with pytest.raises(TransportFailed) as failed:
        ReviewTransport(REPO, lambda: SECRET, send=send)(PATH, GOOD)
    assert len(sent) == 1 and SECRET not in shown(failed.value)
    assert failed.value.__cause__ is None and failed.value.__context__ is None
    assert failed.value.diagnostic == type(error).__name__


@pytest.mark.parametrize('api', ['https://api.github.example', 'https://evil.example/api.github.com', 'http://api.github.com',
                                 'https://api.github.com.evil.example', 'https://uploads.github.com', ''])
def test_only_github_dot_com_receives_the_credential(api):
    asked = []
    with pytest.raises(ValueError):
        ReviewTransport(REPO, lambda: asked.append(1) or TOKEN, send=Wire(answer=(201, b'{}')), api=api)
    assert asked == []


def test_the_canonical_origin_is_the_one_used():
    wire = Wire(answer=(201, b'{"id": 1}'))
    ReviewTransport(REPO, lambda: TOKEN, send=wire, api='https://api.github.com/')(PATH, GOOD)
    assert wire.sent[0][1] == f'https://api.github.com/{PATH}'


class OverHTTPS:
    """The connections the transport opens by default, with no network: each request is kept and answered with ``status``."""

    def __init__(self, status=201, body=b'{"id": 5}', broken=None):
        self.status, self.body, self.broken, self.requests, self.opened, self.closed = status, body, broken or {}, [], [], 0

    def __call__(self, host, *, timeout, context):
        self.opened.append((host, timeout, context))
        return self

    def _step(self, name):
        if name in self.broken:
            raise self.broken[name]

    def connect(self):
        self._step('connect')

    def request(self, method, path, body, headers):
        self.requests.append((method, path, headers, json.loads(body)))
        self._step('request')

    def getresponse(self):
        self._step('getresponse')
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def read(self):
        return self.body

    def close(self):
        self.closed += 1


def through(monkeypatch, *args, **kwargs):
    network = OverHTTPS(*args, **kwargs)
    monkeypatch.setattr(review_transport.http.client, 'HTTPSConnection', network)
    return network, ReviewTransport(REPO, lambda: TOKEN)


@pytest.mark.parametrize('before', [False, True], ids=['alone', 'over a connection made before'])
def test_the_default_connection_sends_one_request_and_reads_the_answer(monkeypatch, before):
    network, made = through(monkeypatch)
    ready = made.connect() if before else None
    assert made(PATH, GOOD, ready=ready) == {'id': 5}
    (method, path, headers, body), = network.requests
    assert (method, path, body) == ('POST', f'/{PATH}', GOOD) and headers['Authorization'] == f'Bearer {TOKEN}'
    (host, timeout, context), = network.opened  # one connection, to GitHub, whose certificate has to be good
    assert (host, timeout, context.verify_mode, context.check_hostname) == (review_transport.HOST, 30.0, ssl.CERT_REQUIRED, True)
    assert review_transport.API == 'https://api.github.com'  # made of the host, which conftest replaces afterwards
    assert network.closed == 1


@pytest.mark.parametrize('status, said', [(403, 'HTTP 403 (permission refused)'), (422, 'HTTP 422 (not accepted)'),
                                          (503, 'HTTP 503 (unavailable)'), (401, 'HTTP 401 (not authenticated)'),
                                          (302, 'HTTP 302 (redirected: not followed)'),
                                          (307, 'HTTP 307 (redirected: not followed)'), (418, 'HTTP 418')])
def test_the_default_connection_keeps_the_status_and_follows_nothing(monkeypatch, status, said):
    network, made = through(monkeypatch, status, f'{{"message": "{SECRET}"}}'.encode())
    with pytest.raises(TransportFailed) as failed:
        made(PATH, GOOD)
    assert (failed.value.diagnostic, failed.value.status) == (said, status)
    assert len(network.requests) == len(network.opened) == network.closed == 1  # once, and there only
    assert SECRET not in shown(failed.value) and TOKEN not in shown(failed.value)


@pytest.mark.parametrize('step', ['connect', 'request', 'getresponse'])
def test_a_failure_of_the_network_says_its_kind_and_never_the_request(monkeypatch, step):
    network, made = through(monkeypatch, broken={step: OSError(f'refused, with Bearer {TOKEN}')})
    with pytest.raises(TransportFailed) as failed:
        made(PATH, GOOD)
    assert str(failed.value) == 'OSError' and failed.value.__cause__ is None and failed.value.__context__ is None
    assert TOKEN not in shown(failed.value) and network.closed >= 1 and len(network.requests) == (step != 'connect')


def test_a_connection_that_cannot_be_made_is_refused_without_the_credential(monkeypatch):
    """A-10: it asks for no credential, sends nothing, and says its kind alone."""
    asked = []
    network = through(monkeypatch, broken={'connect': ssl.SSLCertVerificationError(SECRET)})[0]
    with pytest.raises(TransportRefused) as refused:
        ReviewTransport(REPO, lambda: asked.append(1) or TOKEN).connect()
    assert refused.value.diagnostic == 'SSLCertVerificationError' and SECRET not in shown(refused.value)
    assert refused.value.__cause__ is None and refused.value.__context__ is None
    assert asked == network.requests == [] and network.closed == 1


def test_what_a_failed_connection_means_is_said_in_words():
    """A-16"""
    said = review_transport.unreachable(TransportRefused('SSLCertVerificationError'))
    assert said.startswith('SSLCertVerificationError: ') and 'not trusted by this Python' in said
    assert review_transport.unreachable(TransportRefused('gaierror')) == 'gaierror: no connection to 127.0.0.1:1'  # see conftest
    assert SECRET not in review_transport.unreachable(OSError(SECRET))


# --- the connection, with a real handshake on this machine alone (#115) ---------------------------

@pytest.fixture
def server(tmp_path, monkeypatch):
    """HTTPS with a certificate that only ``trusts`` makes good; ``got`` has every byte of each connection, or None if
    there was no handshake. It stands where GitHub does."""
    if shutil.which('openssl') is None:
        pytest.skip('needs openssl')
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', tmp_path / 'k', '-out', tmp_path / 'c',
                    '-days', '1', '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost'], check=True, capture_output=True)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(tmp_path / 'c', tmp_path / 'k')
    listener = socket.create_server(('localhost', 0))

    class Server:
        def __init__(self):
            self.got, self.seen = [], threading.Semaphore(0)

        def trusts(self):
            trusted = ssl.create_default_context(cafile=str(tmp_path / 'c'))
            monkeypatch.setattr(review_transport.ssl, 'create_default_context', lambda: trusted)

        def received(self, count):
            for _ in range(count):
                assert self.seen.acquire(timeout=20)
            return self.got

    here = Server()

    def serve():
        while True:
            try:
                raw, _ = listener.accept()
            except OSError:
                return
            data = None
            try:
                raw.settimeout(20)
                with context.wrap_socket(raw, server_side=True) as peer:
                    data = b''
                    while not data.endswith(b'}') and (more := peer.recv(65536)):
                        data += more
                    if data:
                        peer.sendall(b'HTTP/1.1 302 Found\r\nLocation: https://localhost/x\r\nContent-Length: 0\r\n\r\n')
            except OSError:  # of the handshake, or of a peer that went away
                pass
            here.got.append(data)
            here.seen.release()
    monkeypatch.setattr(review_transport, 'HOST', f'localhost:{listener.getsockname()[1]}')
    threading.Thread(target=serve, daemon=True).start()
    yield here
    listener.close()


def test_a_certificate_that_is_not_trusted_is_known_before_a_byte_of_the_request(server):
    with pytest.raises(TransportRefused, match='SSLCertVerificationError'):
        review_transport.connect(5)
    assert server.received(1) == [None]


def test_a_connection_is_silent_until_the_one_request_goes_through_it(server):
    server.trusts()
    review_transport.connect(5).close()
    assert server.received(1) == [b'']  # a handshake, and nothing of HTTP
    made = ReviewTransport(REPO, lambda: TOKEN, timeout=5)
    with pytest.raises(TransportFailed, match='redirected: not followed'):
        made(PATH, GOOD, ready=made.connect())
    got = server.received(1)
    assert len(got) == 2 and got[1].startswith(f'POST /{PATH} HTTP/1.1'.encode()) and got[1].count(b'POST') == 1
    # Of the bytes themselves: what is simulated above does not say what http.client adds or leaves out. GitHub
    # answers 403 to a request without a User-Agent, as the pilot of 1.2.0rc1 found.
    lines = got[1].partition(b'\r\n\r\n')[0].split(b'\r\n')[1:]
    sent = [line.partition(b': ') for line in lines]
    assert [value for name, _, value in sent if name.lower() == b'user-agent'] == [b'sawe']


def test_a_connection_that_was_lost_is_not_made_again(server):
    """A-12: ``http.client`` would open another by itself."""
    server.trusts()
    made = ReviewTransport(REPO, lambda: TOKEN, timeout=5)
    ready = made.connect()
    ready.close()
    with pytest.raises(TransportFailed, match='NotConnected'):
        made(PATH, GOOD, ready=ready)
    assert server.received(1) == [b'']


@pytest.mark.parametrize('repository, api', [('not a repository', review_transport.API), (REPO, 'http://api.github.com')])
def test_it_is_made_for_one_repository_over_https(repository, api):
    with pytest.raises(ValueError):
        ReviewTransport(repository, lambda: TOKEN, api=api)


# --- the composition ----------------------------------------------------------------------------

def test_the_default_composition_publishes_nothing(monkeypatch):
    composed = []
    monkeypatch.setattr(cli, '_main', lambda argv, runtimes: composed.extend(runtimes) or 0)
    assert cli.main([]) == 0
    runtime, = composed
    assert (publishing.ADAPTER, publishing.CAPABILITY) not in runtime.capabilities
    assert (publishing.ADAPTER, publishing.CAPABILITY) not in OrcaRuntime().capabilities


def test_a_pilot_composes_the_publisher_for_its_repository():
    made = review_transport.publisher(REPO, lambda: TOKEN, send=Wire(answer=(201, b'{}')))
    assert made.name == 'github-review@1' and made.covers(REPO.upper()) and not made.covers('other/repo')
    assert (publishing.ADAPTER, publishing.CAPABILITY) in OrcaRuntime(publisher=made).capabilities


def test_a_publisher_connects_as_its_transport_does():
    opened = []
    made = review_transport.publisher(REPO, lambda: TOKEN, send=Wire(answer=(201, b'{}')), connect=lambda: opened.append(1))
    made.connect()
    assert opened == [1]
    assert review_transport.publisher(REPO, lambda: TOKEN).connect is not None  # by default, to GitHub
    assert review_transport.publisher(REPO, lambda: TOKEN, send=Wire()).connect is None  # nothing simulated reaches it


# --- publishing through the policy of the pilot profile -----------------------------------------

@pytest.fixture
def press(tmp_path, capsys):
    return Press(tmp_path, capsys)


@pytest.fixture
def policy():
    return OPA(POLICY, 'data.sawe.pilot.decision')


def publishes(press, policy, dispatch, body, wire=None, repository=REPO, **change):
    wire = wire or Wire(press)
    made = review_transport.publisher(repository, lambda: TOKEN, send=wire)
    return press.publishes(dispatch, body, decision=policy, publisher=made, **change), wire


def calls(press, dispatch):
    return press.journal.calls(press.operation(dispatch)['operation_id'])


@needs_opa
def test_a_valid_publication_reserves_one_call_and_posts_one_comment(press, policy):
    dispatch, body = press.starts(), written()
    result, wire = publishes(press, policy, dispatch, body)
    assert result['status'] == 'submitted' and result['receipt']['outcome'] == 'answered'
    assert len(press.posted) == len(wire.sent) == 1 and wire.sent[0][3]['event'] == 'COMMENT'
    call, = calls(press, dispatch)
    assert call['answer']['publisher'] == 'github-review@1' and 'conflict' not in call['answer']
    assert told(press.ends(dispatch)) == COMMITTED
    assert TOKEN.encode() not in (press.path / 'state/journal.db').read_bytes()


def other(press, dispatch, body, **material):
    operation = press.operation(dispatch)
    return parameters_digest({**publishing.material(operation, json.loads(operation['expectation']), body), **material})


@needs_opa
@pytest.mark.parametrize('change', [
    lambda press, d, b: {'expires_at': '2000-01-01T00:00:00Z'}, lambda press, d, b: {'approved': False},
    lambda press, d, b: {'authority_id': None}, lambda press, d, b: {'profile': 'q'},
    lambda press, d, b: {'target': f'{REPO}#1'}, lambda press, d, b: {'capabilities': ['dispatch_developer']},
    lambda press, d, b: {'parameters_digest': None},
    lambda press, d, b: {'parameters_digest': other(press, d, written())},                 # of another text
    lambda press, d, b: {'parameters_digest': other(press, d, b, execution='orca:other')},  # of another execution
    lambda press, d, b: {'parameters_digest': other(press, d, b, head=H3)},                 # of other revisions
    lambda press, d, b: {'parameters_digest': other(press, d, b, pr=PR + 1)}])              # of another target
def test_an_authorization_that_is_not_for_this_publication_posts_nothing(press, policy, change):
    dispatch, body = press.starts(), written()
    result, wire = publishes(press, policy, dispatch, body, **change(press, dispatch, body))
    assert result == {'status': 'denied', 'reasons': ['UNAUTHORIZED_PUBLICATION']}
    assert press.posted == wire.sent == [] and calls(press, dispatch) == []


@needs_opa
def test_a_publisher_for_another_repository_posts_nothing_and_reserves_nothing(press, policy):
    dispatch, body = press.starts(), written()
    result, wire = publishes(press, policy, dispatch, body, repository='other/repo')
    assert result == {'status': 'denied', 'reasons': ['PUBLISHER_OUT_OF_SCOPE']}
    assert press.posted == wire.sent == [] and calls(press, dispatch) == []


@needs_opa
def test_a_fact_that_is_missing_or_false_refuses(press, policy, monkeypatch):
    dispatch, body = press.starts(), written()
    examined = publishing.Publishing._examined

    def without(self, action):
        facts, intent, notes = examined(self, action)
        facts.pop('snapshot_current')
        return facts, intent, notes
    monkeypatch.setattr(publishing.Publishing, '_examined', without)
    result, wire = publishes(press, policy, dispatch, body)
    assert result['status'] == 'denied' and 'SNAPSHOT_NOT_CURRENT' in result['reasons'] and wire.sent == []
    monkeypatch.undo()
    press.pull.head = H3  # the PR moved on: the revisions authorized are not the current ones
    result, wire = publishes(press, policy, dispatch, body)
    assert result['status'] == 'denied' and 'SNAPSHOT_NOT_CURRENT' in result['reasons'] and wire.sent == []


@needs_opa
def test_once_called_it_is_not_asked_again(press, policy):
    dispatch, body = press.starts(), written()
    publishes(press, policy, dispatch, body)
    result, wire = publishes(press, policy, dispatch, body)
    assert result == {'status': 'denied', 'reasons': ['ALREADY_CALLED']} and wire.sent == [] and len(press.posted) == 1


@needs_opa
def test_of_two_at_once_one_posts(press, policy):
    dispatch, body = press.starts(), written()
    entered, release = threading.Event(), threading.Event()

    def held():
        entered.set()
        assert release.wait(20)
    press.before_post = held
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(publishes, press, policy, dispatch, body)
        assert entered.wait(20)
        try:  # reserved and not answered yet: the policy sees the call
            second, wire = publishes(press, policy, dispatch, body)
            assert second == {'status': 'denied', 'reasons': ['ALREADY_CALLED']} and wire.sent == []
        finally:
            release.set()
        assert first.result()[0]['receipt']['outcome'] == 'answered'
    assert len(press.posted) == 1 and told(press.ends(dispatch)) == COMMITTED


@needs_opa
def test_of_two_that_both_pass_the_policy_the_reservation_lets_one_post(press, policy):
    dispatch, body = press.starts(), written()
    both = threading.Barrier(2)

    class Together:
        """Both are allowed before either has reserved anything."""
        def evaluate(self, action, facts):
            decided = policy.evaluate(action, facts)
            both.wait(20)
            return decided
    with ThreadPoolExecutor(2) as pool:
        results = [r[0] for r in pool.map(lambda _: publishes(press, Together(), dispatch, body), range(2))]
    assert sorted(r['status'] for r in results) == ['submitted', 'submitted']
    assert len(press.posted) == 1 and len(calls(press, dispatch)) == 1
    assert told(press.ends(dispatch)) == COMMITTED


class Line:
    """The connections of a publisher: ``failing`` says which of them, in order, cannot be made; ``log``, what happened."""

    def __init__(self, press, *failing):
        self.press, self.failing, self.log, self.wire = press, list(failing), [], Wire(press)

    def connect(self):
        line, number = self, sum(what == 'open' for what, _ in self.log) + 1
        self.log.append(('open', number))
        if self.failing and self.failing.pop(0):
            self.log.append(('closed', number))
            raise TransportRefused('SSLCertVerificationError')

        class Connection:
            def close(self):
                if ('closed', number) not in line.log:
                    line.log.append(('closed', number))
        connection = Connection()
        connection.number = number
        return connection

    def send(self, *request, ready):
        self.log.append(('sent', ready.number))
        return self.wire(*request)

    def all_closed(self):
        return {n for what, n in self.log if what == 'open'} == {n for what, n in self.log if what == 'closed'}

    def publisher(self, credential=lambda: TOKEN):
        return review_transport.publisher(REPO, credential, send=self.send, connect=self.connect)


@needs_opa
def test_without_a_connection_nothing_is_reserved_and_it_is_published_later(press, policy):
    """A-11, A-14: the policy refuses it, and one of 1.1.0, which does not know the fact, changes nothing."""
    dispatch, body = press.starts(), written()
    line = Line(press, True)
    assert press.publishes(dispatch, body, decision=policy, publisher=line.publisher()) == {
        'status': 'denied', 'reasons': ['GITHUB_NOT_REACHABLE']}
    for failing in ([True, True], [False, True]):
        line = Line(press, *failing)
        with pytest.raises(JournalError, match='nothing was reserved or sent.*SSLCertVerificationError'):
            press.publishes(dispatch, body, decision=Says(True), publisher=line.publisher())
        assert line.all_closed() and line.wire.sent == []
    assert calls(press, dispatch) == [] and press.posted == []
    line = Line(press)
    assert press.publishes(dispatch, body, decision=policy, publisher=line.publisher())['receipt']['outcome'] == 'answered'
    # A-12, A-13: one to know, closed; and one that was made before the call and through which it went.
    assert line.log == [('open', 1), ('closed', 1), ('open', 2), ('sent', 2), ('closed', 2)] and len(press.posted) == 1
    assert told(press.ends(dispatch)) == COMMITTED


def test_the_connection_is_there_before_the_call_is_reserved(press, monkeypatch):
    dispatch, body = press.starts(), written()
    line, real = Line(press), Journal.begin_call

    def begun(self, *args, **kwargs):
        line.log.append(('reserved', None))
        return real(self, *args, **kwargs)
    monkeypatch.setattr(Journal, 'begin_call', begun)
    press.publishes(dispatch, body, decision=Says(True), publisher=line.publisher())
    assert line.log[2:] == [('open', 2), ('reserved', None), ('sent', 2), ('closed', 2)]


@pytest.mark.parametrize('late', [0, 7200])
def test_R124_03_an_authorization_that_expires_as_it_connects_publishes_nothing(press, monkeypatch, late):
    dispatch, body = press.starts(), written()
    line, now, real = Line(press), [0], time.time
    limit = datetime.fromtimestamp(real() + 3600, timezone.utc).isoformat()
    monkeypatch.setattr(time, 'time', lambda: real() + now[0])
    connect = line.connect

    def slowly():
        made = connect()
        now[0] += late if made.number == 2 else 0  # the first one is of the observation
        return made
    line.connect = slowly
    if not late:
        assert press.publishes(dispatch, body, decision=Says(True), publisher=line.publisher(), expires_at=limit)['status'] == 'submitted'
        return
    with pytest.raises(JournalError, match='nothing was reserved or sent: the authorization expired'):
        press.publishes(dispatch, body, decision=Says(True), publisher=line.publisher(), expires_at=limit)
    assert calls(press, dispatch) == [] and press.posted == line.wire.sent == [] and line.all_closed()


class Late:
    """An authorization that expires as ``at`` is done, on a clock of its own."""

    def __init__(self, press, monkeypatch, at):
        self.line, self.now, self.real, self.at = Line(press), 0, time.time, at
        self.limit = datetime.fromtimestamp(self.real() + 3600, timezone.utc).isoformat()
        monkeypatch.setattr(time, 'time', lambda: self.real() + self.now)
        begin = Journal.begin_call

        def begun(*args, **kwargs):
            taken = begin(*args, **kwargs)
            self.passes('begin_call')
            return taken
        monkeypatch.setattr(Journal, 'begin_call', begun)

    def passes(self, what):
        self.now += 7200 if what == self.at else 0

    def credential(self):
        self.passes('credential')
        return TOKEN


@needs_opa
@pytest.mark.parametrize('at', ['begin_call', 'credential', 'encoding', None])
def test_R124_13_what_expired_before_the_request_is_not_sent_and_is_no_doubt(press, policy, monkeypatch, at):
    dispatch, body = press.starts(), written()
    late, dumps = Late(press, monkeypatch, at), json.dumps

    def encoding(value, *args, **kwargs):  # the last thing that is done before the request
        if isinstance(value, dict) and set(value) == {'commit_id', 'event', 'body'}:
            late.passes('encoding')
        return dumps(value, *args, **kwargs)
    monkeypatch.setattr(review_transport.json, 'dumps', encoding)

    def publishes(limit, line=late.line):
        return press.publishes(dispatch, body, decision=policy, publisher=line.publisher(late.credential), expires_at=limit)
    if at is None:
        assert publishes(late.limit)['receipt']['outcome'] == 'answered' and len(late.line.wire.sent) == 1
        return
    with pytest.raises(JournalError, match='nothing was sent') as refused:
        publishes(late.limit)
    call, = calls(press, dispatch)
    assert refused.value.told == {'outcome': 'not_sent', 'reason': 'authorization_expired', 'call_id': call['call_id']}
    assert (call['unsent'], call['doubts'], call['answer']) == ('authorization_expired', [], None)
    assert late.line.wire.sent == press.posted == [] and late.line.all_closed()
    assert publishes(late.limit)['status'] == 'denied' and len(calls(press, dispatch)) == 1  # the same authorization is no other
    again = datetime.fromtimestamp(time.time() + 3600, timezone.utc).isoformat()
    late.at, line = None, Line(press)
    assert publishes(again, line)['receipt']['outcome'] == 'answered' and len(line.wire.sent) == len(press.posted) == 1
    first, second = calls(press, dispatch)
    assert first == call and second['call_id'] != call['call_id'] and second['answer']
    assert publishes(again, line) == {'status': 'denied', 'reasons': ['ALREADY_CALLED']} and len(press.posted) == 1
    ended = press.ends(dispatch)
    assert told(ended) == COMMITTED
    assert [c.get('unsent') for c in ended['observation']['calls']] == ['authorization_expired', None]
    assert not any('unresolved' in c for c in ended['observation']['calls'])


@needs_opa
def test_R124_13_a_call_that_was_not_sent_leaves_the_operation_in_no_doubt(press, policy, monkeypatch):
    dispatch, body = press.starts(), written()
    late = Late(press, monkeypatch, 'begin_call')
    with pytest.raises(JournalError, match='nothing was sent'):
        press.publishes(dispatch, body, decision=policy, publisher=late.line.publisher(), expires_at=late.limit)
    ended = press.ends(dispatch)
    call, = ended['observation']['calls']
    assert call['unsent'] == 'authorization_expired' and 'unresolved' not in call
    assert 'call_unresolved' not in json.dumps(ended)


def test_R124_13_a_publisher_that_asks_nothing_is_not_called_once_it_expired(press, monkeypatch):
    dispatch, body = press.starts(), written()
    late = Late(press, monkeypatch, 'begin_call')

    class Publisher:
        name, publish = 'other@1', None  # it cannot even be called
    with pytest.raises(JournalError, match='nothing was sent'):
        press.publishes(dispatch, body, decision=Says(True), publisher=Publisher(), expires_at=late.limit)
    assert calls(press, dispatch)[0]['unsent'] == 'authorization_expired'


def test_R124_13_only_the_transport_says_that_nothing_was_sent(press):
    """Whatever else a publisher raises, it may have been sent."""
    dispatch, body = press.starts(), written()

    class Publisher:
        name = 'other@1'

        def publish(self, *_, **__):
            raise JournalError('nothing was sent (authorization_expired)')
    made = press.publishes(dispatch, body, decision=Says(True), publisher=Publisher())
    assert made['receipt']['outcome'] == 'unresolved' and calls(press, dispatch)[0]['unsent'] is None


def test_R124_13_one_call_is_taken_after_one_that_was_not_sent(tmp_path):
    journal, other = Journal(tmp_path / 'j.db'), Journal(tmp_path / 'j.db')
    op = journal.adopt(operation_key='k', capability='c', target='t', dispatch_id='d', expectation={}, executor='orca')[0]['operation_id']
    asked = {'execution': 'orca:d', 'effect': 'e', 'intent': {}}
    first, mine = journal.begin_call(op, **asked)
    assert mine and other.begin_call(op, **asked) == (first, False)
    for change in ({'unsent': 'whatever it says'}, {'unsent': 'no_credential', 'doubt': 'x'}, {}):
        with pytest.raises(JournalError):
            journal.record_call(op, first['call_id'], **change)
    journal.record_call(op, first['call_id'], unsent='no_credential')
    for change in ({'answer': {'x': 1}}, {'doubt': 'x'}, {'unsent': 'no_credential'}):
        with pytest.raises(JournalError, match='both sent and not sent'):
            journal.record_call(op, first['call_id'], **change)
    barrier = threading.Barrier(2)

    def takes(own):
        barrier.wait()
        return own.begin_call(op, **asked)
    with ThreadPoolExecutor(2) as pool:
        taken = list(pool.map(takes, (journal, other)))
    assert sorted(mine for _, mine in taken) == [False, True] and taken[0][0] == taken[1][0] and len(journal.calls(op)) == 2
    second = taken[0][0]['call_id']
    journal.record_call(op, second, doubt='TimeoutError')
    with pytest.raises(JournalError, match='both sent and not sent'):
        journal.record_call(op, second, unsent='no_credential')
    assert other.begin_call(op, **asked)[1] is False and len(journal.calls(op)) == 2


@pytest.mark.parametrize('how', ['refused', 'taken', 'interrupted'])
def test_a_connection_that_is_not_used_is_closed(press, monkeypatch, how):
    """A-13: the journal refuses, another process already made the call, or this one is interrupted."""
    dispatch, body = press.starts(), written()
    line, real = Line(press), Journal.begin_call

    def begun(self, *args, **kwargs):
        if how == 'taken':
            real(self, *args, **kwargs)
            return real(self, *args, **kwargs)
        raise JournalError('no') if how == 'refused' else KeyboardInterrupt
    monkeypatch.setattr(Journal, 'begin_call', begun)
    if how == 'taken':
        assert press.publishes(dispatch, body, decision=Says(True), publisher=line.publisher())['receipt']['outcome'] == 'unresolved'
    else:
        with pytest.raises((JournalError, KeyboardInterrupt)):
            press.publishes(dispatch, body, decision=Says(True), publisher=line.publisher())
    assert line.all_closed() and line.wire.sent == [] and press.posted == []


@needs_opa
def test_a_call_already_made_opens_no_connection(press, policy):
    dispatch, body = press.starts(), written()
    publishes(press, policy, dispatch, body)
    line = Line(press, True, True)
    assert press.publishes(dispatch, body, decision=policy, publisher=line.publisher())['reasons'] == ['ALREADY_CALLED']
    assert press.publishes(dispatch, body, decision=Says(True), publisher=line.publisher())['receipt']['outcome'] == 'answered'
    assert line.log == [] and len(press.posted) == 1


def test_a_failure_after_the_connection_is_a_doubt_and_the_call_is_not_made_again(press):
    """A-15"""
    dispatch, body = press.starts(), written()
    line = Line(press)

    def broken(*_):
        raise ConnectionResetError(SECRET)
    line.wire.answer = broken
    made = press.publishes(dispatch, body, decision=Says(True), publisher=line.publisher())
    assert made['receipt']['outcome'] == 'unresolved' and line.all_closed()
    line = Line(press)
    assert press.publishes(dispatch, body, decision=Says(True), publisher=line.publisher())['receipt']['outcome'] == 'unresolved'
    assert line.log == [] and press.posted == [] and len(calls(press, dispatch)) == 1


def lost(press):
    def late():
        raise TimeoutError
    press.after_post = late


@needs_opa
@pytest.mark.parametrize('how, posted', [('timeout', 1), ('interrupted', 0), ('not_json', 1), ('no_identity', 1)])
def test_an_answer_that_does_not_come_leaves_the_call_unresolved_and_is_never_repeated(press, policy, how, posted):
    dispatch, body = press.starts(), written()
    wire = Wire(press)
    if how == 'timeout':
        lost(press)
    elif how == 'interrupted':
        wire.answer = lambda: (_ for _ in ()).throw(ConnectionResetError())
    else:
        def answer():
            press.post(PATH, {**GOOD, 'commit_id': json.loads(press.operation(dispatch)['expectation'])['contract']['binding']['snapshot']['head'], 'body': body})
            return 201, b'[]' if how == 'not_json' else json.dumps({'id': 'x'}).encode()
        wire.answer = answer
    result, _ = publishes(press, policy, dispatch, body, wire=wire)
    assert result['receipt']['outcome'] == 'unresolved' and len(press.posted) == posted
    press.after_post = lambda: None
    again, wire = publishes(press, policy, dispatch, body)
    assert again == {'status': 'denied', 'reasons': ['ALREADY_CALLED']} and wire.sent == []
    # A review there, alone, with the same text and commit, is not the one of this call.
    ended = press.ends(dispatch)
    assert told(ended)[:2] == ('worker_completed', 'unproven') and leaf(ended)['satisfaction'] is not True
    assert len(press.posted) == posted


@needs_opa
@pytest.mark.parametrize('answer, reason', [
    ({'html_url': f'https://github.com/{REPO}/pull/1#pullrequestreview-9'}, 'receipt_identity_in_conflict'),
    ({'commit_id': H3}, 'receipt_in_conflict'), ({'state': 'APPROVED'}, 'receipt_in_conflict')])
def test_an_answer_that_contradicts_the_call_confirms_nothing(press, policy, answer, reason):
    dispatch, body = press.starts(), written()
    press.answer = answer
    publishes(press, policy, dispatch, body)
    ended = press.ends(dispatch)
    assert told(ended)[:2] == ('worker_completed', 'unproven') and reason in leaf(ended)['reasons'] and len(press.posted) == 1


@needs_opa
def test_an_incomplete_reading_settles_nothing_and_the_next_one_concludes(press, policy):
    dispatch, body = press.starts(), written()
    publishes(press, policy, dispatch, body)
    read = press.pull.published
    press.pull.published = lambda asked, size=100: (json.dumps({'errors': [{'message': 'x'}]}) if ' reviews(' in asked['query']
                                                     else read(asked, size))
    ended = press.ends(dispatch)
    assert ended['state'] == 'worker_completed' and leaf(ended)['satisfaction'] is not True
    press.pull.published = read
    assert told(press.track(dispatch)) == COMMITTED and len(press.posted) == 1


@needs_opa
def test_rules_that_fail_keep_the_receipt_and_it_concludes_once_they_are_back(press, policy, monkeypatch):
    dispatch, body = press.starts(), written()
    publishes(press, policy, dispatch, body)
    receipt, = calls(press, dispatch)
    real = reviews.JUDGMENT.conclude
    monkeypatch.setattr(reviews.JUDGMENT, 'conclude', lambda *a, **k: (_ for _ in ()).throw(RuleError('simulated')))
    failed = press.ends(dispatch)
    assert failed['state'] == 'worker_completed' and failed['observation']['evaluation']['unsupported'] == 'rules_failed'
    assert press.close(dispatch, code=1)['status'] == 'error' and press.operation(dispatch)['state'] == 'worker_completed'
    monkeypatch.setattr(reviews.JUDGMENT, 'conclude', real)
    assert told(press.track(dispatch)) == COMMITTED
    assert calls(press, dispatch) == [receipt] and len(press.posted) == 1


@needs_opa
def test_a_credential_that_fails_after_the_reservation_is_no_doubt_and_its_words_are_not_said(press, policy):
    """R124-13: nothing was sent, and it is known. Another request, with the credential there, publishes it once."""
    dispatch, body = press.starts(), written()

    def credential():
        raise RuntimeError(SECRET)
    made = review_transport.publisher(REPO, credential, send=Wire(press))
    with pytest.raises(JournalError, match='nothing was sent') as refused:
        press.publishes(dispatch, body, decision=policy, publisher=made)
    call, = calls(press, dispatch)
    assert refused.value.told == {'outcome': 'not_sent', 'reason': 'no_credential', 'call_id': call['call_id']}
    assert press.posted == [] and (call['unsent'], call['doubts'], call['answer']) == ('no_credential', [], None)
    again, wire = publishes(press, policy, dispatch, body)
    assert again['receipt']['outcome'] == 'answered' and len(wire.sent) == len(press.posted) == 1
    assert told(press.ends(dispatch)) == COMMITTED
    assert SECRET.encode() not in (press.path / 'state/journal.db').read_bytes()


@needs_opa
@pytest.mark.parametrize('status, posted', [(403, 0), (422, 0), (503, 1)])
def test_a_status_that_is_not_a_success_is_kept_as_the_doubt_and_proves_nothing(press, policy, status, posted):
    dispatch, body = press.starts(), written()

    def answer():
        if posted:  # GitHub made it, and said it could not: nothing that is read can tell it was this call
            head = json.loads(press.operation(dispatch)['expectation'])['contract']['binding']['snapshot']['head']
            press.post(PATH, {**GOOD, 'commit_id': head, 'body': body})
        return status, f'{{"message": "{SECRET}"}}'.encode()
    result, wire = publishes(press, policy, dispatch, body, wire=Wire(answer=answer))
    said = review_transport._said(status)
    assert result['receipt']['outcome'] == 'unresolved' and result['receipt']['doubts'] == [f'TransportFailed: {said}']
    assert len(wire.sent) == 1 and len(press.posted) == posted
    again, wire = publishes(press, policy, dispatch, body)
    assert again == {'status': 'denied', 'reasons': ['ALREADY_CALLED']} and wire.sent == []
    ended = press.ends(dispatch)
    assert told(ended)[:2] == ('worker_completed', 'unproven') and leaf(ended)['satisfaction'] is not True
    assert SECRET.encode() not in (press.path / 'state/journal.db').read_bytes()


def test_only_a_diagnostic_made_to_be_said_joins_the_doubt():
    assert publishing._doubt(TimeoutError(SECRET)) == 'TimeoutError'
    assert publishing._doubt(TransportFailed('HTTP 403 (permission refused)', 403)) == 'TransportFailed: HTTP 403 (permission refused)'
    assert publishing._doubt(TransportFailed('ConnectionResetError')) == 'TransportFailed: ConnectionResetError'
    for words in (SECRET, f'Bearer {SECRET}\nX: y', 'HTTP 403 (x) ' + SECRET, 'SyntheticSecretMarker7f3a9c'):
        odd = RuntimeError('x')
        odd.diagnostic = words
        assert publishing._doubt(odd) == 'RuntimeError' and publishing._doubt(TransportFailed(words)) == 'TransportFailed'
