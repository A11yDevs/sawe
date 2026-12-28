"""Giving up a review whose call to publish was never answered (section 18 of docs/specs/1.2.0/qualificacao-operacional.md).

The pilot of 1.2.0rc1 left one: GitHub refused the call with ``HTTP 403``, which SAWE keeps as a call in doubt. Its operation
could not end in any way, and no plan could be made for that PR. Orca and GitHub are simulated.
"""
import json
import shlex
import sys

import pytest

from sawe.journal import ACTIVE
from sawe.managed import admitted
from sawe_orca import grants, unanswered
from sawe_orca.github import GitHub, GitHubError
from sawe_orca.orca import Orca, OrcaError
from sawe_orca.review_transport import TransportFailed
from test_documents import needs_opa
from test_grants import Typed, unflushed  # noqa: F401 - a fixture that is used by all
from test_grants_publish import TEXT, Ready
from test_managed import desk  # noqa: F401 - a fixture
from test_review_receipt import written

pytestmark = needs_opa
WHY = ('--reason', 'its publication was not answered')


class Doubtful(Ready):
    """A review whose worker ended and whose one call was refused by GitHub after it was sent: ``call``."""

    def __init__(self, path, capsys, arrives=False):
        super().__init__(path, capsys)

        def refused():
            raise TransportFailed('HTTP 403 (permission refused)', 403)
        setattr(self, 'after_post' if arrives else 'before_post', refused)
        grant = self.granted()
        self.ends(self.dispatch_id)
        assert self.publish_with(self.dispatch_id, TEXT, grant)[1]['receipt']['outcome'] == 'unresolved'
        self.before_post = self.after_post = lambda: None
        self.call, = (c['call_id'] for c in self.journal.calls(self.op))
        self.track(self.op)
        self.edit('update events set at = at - 1000')

    def settle(self, line='AUTHORIZE\n'):
        seen = Typed()
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(sys, 'stdin', Typed(line))
            patch.setattr(sys, 'stderr', seen)
            code = grants.main(['settle', self.op, '--profile', 'p', '--output', str(self.output), '--config-dir', str(self.path),
                                '--state-dir', str(self.path / 'state')], orca=Orca(runner=self.orca), github=GitHub(runner=self.gh))
        return code, json.loads(self.capsys.readouterr().out), seen.shown

    def gives_up(self, call=None, code=0, grant=True):
        given = ('--authorization', str(self.output)) if grant else ()
        return self.run(*given, 'operation', 'close', self.op, '--profile', 'p', '--unanswered', call or self.call, *WHY, code=code)

    def state(self):
        return self.journal.get(self.op)['state']

    def keeps(self, code):
        """Neither authorized nor closed, and nothing sent."""
        before = self.recorded()
        got, out, shown = self.settle()
        assert got == 1 and f'({code})' in out['message'] and shown == '' and not self.output.exists(), out
        assert self.recorded() == before and self.state() == 'worker_completed'
        return out['message']


@pytest.fixture
def doubtful(tmp_path, capsys):
    return Doubtful(tmp_path, capsys)


def test_a_human_gives_it_up_and_nothing_is_told_as_published(doubtful):
    assert doubtful.state() == 'worker_completed' and doubtful.state() in ACTIVE
    refused = doubtful.run('operation', 'close', doubtful.op, '--profile', 'p', *WHY, code=1)
    assert 'a call may have published' in refused['message']  # what there was: no way out
    posted, recorded = len(doubtful.posted), doubtful.recorded()
    code, out, shown = doubtful.settle()
    assert code == 0 and doubtful.recorded() == recorded, out  # it only authorizes
    assert doubtful.call in shown and 'TransportFailed' in shown and 'NOT proven' in shown and '0 reviews, all read' in shown
    command = shlex.split(out['command'])
    assert command[-5:] == ['p', '--unanswered', doubtful.call, *WHY][-5:]
    closed = doubtful.run(*command[command.index('--authorization'):])
    assert (closed['kind'], closed['state'], closed['risk']) == ('abandoned', 'abandoned', unanswered.RISK)
    assert doubtful.state() == 'abandoned' and len(doubtful.posted) == posted
    call, = doubtful.journal.calls(doubtful.op)
    assert call['answer'] is None and call['unsent'] is None and call['doubts'] == ['TransportFailed']
    detail = json.loads([e for e in doubtful.journal.events(doubtful.op) if e['kind'] == 'abandoned'][0]['detail'])
    assert detail['evidence']['risk'] == unanswered.RISK and detail['evidence']['call'] == doubtful.call
    assert detail['authority']['id'] == out['authority_id'] and detail['reason'] == WHY[1]
    assert detail['observation']['objective']['status'] != 'proven'
    assert doubtful.run('operation', 'close', doubtful.op, '--profile', 'p', '--unanswered', doubtful.call, *WHY, code=1)


def test_other_reviews_of_the_pr_do_not_hold_it(doubtful):
    doubtful.pull.post(written(), 'review')  # another text, after the call
    doubtful.pull.post('looks fine', 'review')
    doubtful.pull.post(TEXT)  # the same text, by hand, as a comment: a call makes a review
    assert doubtful.settle()[0] == 0
    assert doubtful.gives_up()['read'] == {'reviews': 2}


def test_what_may_be_of_the_call_holds_it(tmp_path, capsys):
    arrived = Doubtful(tmp_path, capsys, arrives=True)  # GitHub made the review, and its answer was lost
    assert arrived.keeps('may_be_published').endswith(f': {arrived.pull._number}')


@pytest.mark.parametrize('change', [{'includesCreatedEdit': True}, {'includesCreatedEdit': None}, {'submittedAt': None, 'body': TEXT}])
def test_a_review_whose_first_text_or_date_is_not_known_holds_it(doubtful, change):
    doubtful.pull.post('something else', 'review')
    doubtful.pull.reviews[-1].update(change)
    doubtful.keeps('may_be_published')


def test_a_review_from_before_the_call_does_not(doubtful):
    doubtful.pull.post(TEXT, 'review')
    doubtful.pull.reviews[-1].update(submittedAt='2020-01-01T00:00:00Z', includesCreatedEdit=True)
    assert doubtful.settle()[0] == 0


def test_one_that_appears_after_it_was_authorized_holds_it(doubtful):
    assert doubtful.settle()[0] == 0
    doubtful.pull.post(TEXT, 'review')
    out = doubtful.gives_up(code=1)
    assert (out['kind'], out['code']) == ('abstain', 'may_be_published') and doubtful.state() == 'worker_completed'


def test_a_call_that_was_just_made_waits(doubtful):
    doubtful.edit('update events set at = at + 900')
    assert 'wait 5' in doubtful.keeps('too_early')


def test_what_was_not_read_holds_it(doubtful, monkeypatch):
    def fails(*_, **__):
        raise GitHubError('x')
    with monkeypatch.context() as patch:
        patch.setattr(GitHub, 'publications', fails)
        doubtful.keeps('pr_not_read')

    def silent(*_, **__):
        raise OrcaError('x')
    monkeypatch.setattr(Orca, 'worker', silent)
    doubtful.keeps('orca_unavailable')


@pytest.mark.parametrize('liveness', ['live', 'unverifiable'])
def test_a_worker_that_may_still_act_holds_it(doubtful, liveness):
    doubtful.host.finish(doubtful.dispatch_id, 'succeeded', liveness)
    doubtful.keeps('worker_not_ended')


def test_a_worker_of_another_run_is_not_the_one_that_ended(doubtful):
    doubtful.host.workers[doubtful.dispatch_id]['dispatch']['runId'] = 'run_other'
    doubtful.keeps('another_execution')


def test_only_the_call_that_is_unanswered_is_named(doubtful):
    assert doubtful.settle()[0] == 0
    doubtful.gives_up('call_other', code=1)
    assert doubtful.state() == 'worker_completed'


def test_without_an_exact_authorization_it_says_which_command_writes_one(doubtful):
    out = doubtful.gives_up(code=1, grant=False)
    assert out['code'] == 'authorization_required' and 'sawe_orca.grants settle' in out['command']
    assert doubtful.settle()[0] == 0
    grant = json.loads(doubtful.output.read_text())
    for change in ({'parameters_digest': 'x'}, {'expires_at': '2000-01-01T00:00:00Z'}, {'capabilities': ['settle_not_started']},
                   {'target': 'o/r#9'}, {'authority_id': ''}):
        doubtful.output.write_text(json.dumps({**grant, **change}))
        assert doubtful.gives_up(code=1)['code'] == 'authorization_required', change
    assert doubtful.state() == 'worker_completed'


def test_nothing_is_written_unless_the_word_is_typed(doubtful):
    code, out, _ = doubtful.settle('no\n')
    assert code == 1 and not doubtful.output.exists() and doubtful.state() == 'worker_completed'


def test_one_that_made_no_call_is_not_closed_this_way(tmp_path, capsys):
    ready = Ready(tmp_path, capsys)
    ready.ends(ready.dispatch_id)
    out = ready.run('operation', 'close', ready.op, '--profile', 'p', '--unanswered', 'call_x', *WHY, code=1)
    assert out['code'] == 'nothing_unanswered' and ready.journal.get(ready.op)['state'] == 'worker_completed'


def test_taking_the_risk_of_one_call_does_not_take_that_of_another():
    calls = [{'call_id': 'a', 'unresolved': 'w'}, {'call_id': 'b', 'unresolved': 'w'}]
    seen = {'worker': {'status': 'ended'}, 'calls': calls}
    assert admitted('abandon', 'worker_completed', seen, taken=('a',))[1].endswith(': b (w)')
    assert admitted('abandon', 'worker_completed', seen, taken=('a', 'b')) == ('abandoned', None)
    assert admitted('abandon', 'worker_completed', {**seen, 'unread': {'x': 'y'}}, taken=('a', 'b'))[0] == 'worker_completed'


# The effort that Orca takes out of the name of a model ----------------------------------------------------------------

@pytest.mark.parametrize('asked, launched, effort, same', [
    ('p/m-high', 'p/m', 'high', True), ('p/m-high', 'p/m', 'low', False), ('p/m-high', 'p/m', None, False),
    ('p/m-high', 'p/n', 'high', False), ('p/m', 'p/m', 'high', True)])
def test_a_model_asked_for_with_its_effort_is_the_one_launched_with_it(desk, asked, launched, effort, same):  # noqa: F811
    dispatch = desk.host.dispatch(1, 'developer', model=launched, asked=asked)
    desk.host.workers[dispatch]['worker']['startOptions']['launch']['effective']['effort'] = effort
    desk.register(dispatch)
    seen = desk.track(dispatch)['observation']
    assert [d['field'] for d in seen['divergences']] == ([] if same else ['model'])
    assert seen['compliance']['checks']['model'] == ('satisfied' if same else 'violated')
