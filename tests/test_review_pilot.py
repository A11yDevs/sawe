"""The pilot of R21: a REST transport that only comments, and the policy of a pilot profile for ``publish_review``.

Every request goes to a simulated GitHub: ``press.post`` keeps what was published, and ``sent`` each request the
transport made. Nothing here reaches a network, and the default composition publishes nothing.
"""
import email.message
import io
import json
import threading
import traceback
import urllib.request
import urllib.response
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from acp_fixtures import H3, PR, REPO
from sawe.authorization import parameters_digest
from sawe.opa import OPA
from sawe_dev.effect_verification import reviews
from sawe.rules import RuleError
from sawe_orca import cli, publishing, review_transport
from sawe_orca.review_transport import TransportFailed, TransportRefused, ReviewTransport
from sawe_orca.runtime import OrcaRuntime
from test_documents import needs_opa
from test_review_receipt import COMMITTED, Press, leaf, told, written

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


class GitHubOverHTTPS(urllib.request.BaseHandler):
    """The HTTPS of the default opener, with no network: each request is kept and answered with ``status``."""

    handler_order = 400

    def __init__(self, status, body=b'{"id": 5}', location='https://elsewhere.example/stolen'):
        self.status, self.body, self.location, self.requests = status, body, location, []

    def https_open(self, request):
        self.requests.append((request.get_method(), request.full_url, dict(request.header_items())))
        headers = email.message.Message()
        headers['Location'] = self.location
        answer = urllib.response.addinfourl(io.BytesIO(self.body), headers, request.full_url, self.status)
        answer.msg = 'simulated'
        return answer


def through(monkeypatch, status, **answer):
    handler = GitHubOverHTTPS(status, **answer)
    monkeypatch.setattr(review_transport.urllib.request, 'HTTPSHandler', lambda: handler)
    return handler, ReviewTransport(REPO, lambda: TOKEN)


def test_the_default_opener_sends_one_request_and_reads_the_answer(monkeypatch):
    handler, made = through(monkeypatch, 201)
    assert made(PATH, GOOD) == {'id': 5}
    (method, url, headers), = handler.requests
    assert (method, url) == ('POST', f'https://api.github.com/{PATH}') and headers['Authorization'] == f'Bearer {TOKEN}'


@pytest.mark.parametrize('status, said', [(403, 'HTTP 403 (permission refused)'), (422, 'HTTP 422 (not accepted)'),
                                          (503, 'HTTP 503 (unavailable)'), (401, 'HTTP 401 (not authenticated)'),
                                          (302, 'HTTP 302 (redirected: not followed)'),
                                          (307, 'HTTP 307 (redirected: not followed)'), (418, 'HTTP 418')])
def test_the_default_opener_keeps_the_status_and_follows_nothing(monkeypatch, status, said):
    handler, made = through(monkeypatch, status, body=f'{{"message": "{SECRET}"}}'.encode())
    with pytest.raises(TransportFailed) as failed:
        made(PATH, GOOD)
    assert (failed.value.diagnostic, failed.value.status) == (said, status)
    assert len(handler.requests) == 1 and handler.requests[0][1] == f'https://api.github.com/{PATH}'  # once, and there only
    assert SECRET not in shown(failed.value) and TOKEN not in shown(failed.value) and 'elsewhere' not in shown(failed.value)


def test_a_failure_of_the_network_says_its_kind_and_never_the_request(monkeypatch):
    def broken(self, request, timeout=None):
        raise OSError(f'refused, with {request.headers}')
    monkeypatch.setattr(review_transport.urllib.request.OpenerDirector, 'open', broken)
    with pytest.raises(TransportFailed) as failed:
        review_transport._send('POST', 'https://api.github.com/x', {'Authorization': f'Bearer {TOKEN}'}, b'{}', 1.0)
    assert str(failed.value) == 'OSError' and failed.value.__cause__ is None and failed.value.__context__ is None
    assert TOKEN not in shown(failed.value)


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
def test_a_credential_that_fails_after_the_reservation_leaves_a_doubt_without_a_post_or_its_words(press, policy):
    dispatch, body = press.starts(), written()

    def credential():
        raise RuntimeError(SECRET)
    made = review_transport.publisher(REPO, credential, send=Wire(press))
    result = press.publishes(dispatch, body, decision=policy, publisher=made)
    assert result['receipt'] == {**result['receipt'], 'outcome': 'unresolved', 'doubts': ['TransportRefused: no usable credential']}
    assert press.posted == [] and len(calls(press, dispatch)) == 1
    again, wire = publishes(press, policy, dispatch, body)
    assert again == {'status': 'denied', 'reasons': ['ALREADY_CALLED']} and wire.sent == []
    assert told(press.ends(dispatch))[:2] == ('worker_completed', 'unproven')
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
