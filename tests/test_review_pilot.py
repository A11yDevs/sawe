"""The pilot of R21: a REST transport that only comments, and the policy of a pilot profile for ``publish_review``.

Every request goes to a simulated GitHub: ``press.post`` keeps what was published, and ``sent`` each request the
transport made. Nothing here reaches a network, and the default composition publishes nothing.
"""
import json
import threading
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


def test_a_redirect_is_not_followed():
    with pytest.raises(TransportFailed):
        review_transport._NoRedirect().redirect_request(None, None, 307, 'moved', {}, 'https://elsewhere')


def test_a_failure_of_the_network_says_its_kind_and_never_the_request(monkeypatch):
    def broken(self, request, timeout=None):
        raise OSError(f'refused, with {request.headers}')
    monkeypatch.setattr(review_transport.urllib.request.OpenerDirector, 'open', broken)
    with pytest.raises(TransportFailed) as failed:
        review_transport._send('POST', 'https://api.github.com/x', {'Authorization': f'Bearer {TOKEN}'}, b'{}', 1.0)
    assert str(failed.value) == 'OSError' and failed.value.__cause__ is None and failed.value.__suppress_context__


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
