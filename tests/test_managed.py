"""Operations dispatched by the Coordinator, registered and followed by SAWE.

``Host`` stands for the processes SAWE reads (``orca``, ``opencode``) with the
shapes they really answer; everything else is the real CLI and runtime.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from acp_fixtures import (BASE, H1, H2, H3, PR, PROFILE, REPO, Observer, PullRequest, considers, finding, proposal,
                          responds_to)
from sawe.cli import main
from sawe.journal import Journal, JournalError, WorktreeBusyError
from sawe.managed import assess, compatibility, next_state
from sawe_orca.adapter import reconcile_operations
from sawe_orca.github import GitHub
from sawe_orca.opencode import OpenCode
from sawe_orca.orca import Orca
from sawe_orca.pi import Pi
from sawe_orca.runtime import OrcaRuntime, parameters_digest
from sawe_orca.transcript import RuntimeEvidenceError

ISSUE, BRANCH = 643, 'topic'
TARGET, TREE, MODEL = f'{REPO}#{PR}', '/w/pr-1', 'provider/model-a'
OPERATIONS = json.loads((Path(__file__).parents[1] / 'integration/profiles/acessilia-observe.json')
                        .read_text())['config']['operations']
ALLOW = {'action': '*', 'resource': '*', 'effect': 'allow'}
AGENTS = [{'id': 'developer', 'permissions': [ALLOW]},
          {'id': 'architect', 'permissions': [ALLOW]},
          {'id': 'reviewer', 'permissions': [
              ALLOW, {'action': 'edit', 'resource': '*', 'effect': 'deny'},
              {'action': 'shell', 'resource': 'git push *', 'effect': 'deny'}]}]


class Host:
    """What the Coordinator did outside SAWE. SAWE may only read it."""

    def __init__(self, path):
        self.workers, self.sessions, self.calls, self.agents = {}, {}, [], json.loads(json.dumps(AGENTS))
        self.opencode_up, self.pi = True, path / 'pi'

    def dispatch(self, number, profile, *, directory=TREE, model=MODEL, runtime='opencode', folder='', asked=MODEL):
        """The Coordinator starts a worker; the runtime serves it with ``profile``."""
        ids = f'ctx_{number:012x}', f'task_{number:012x}'
        at = datetime.now(timezone.utc) - timedelta(seconds=5)
        self.workers[ids[0]] = {
            'dispatch': {'id': ids[0], 'runId': 'run_1', 'taskId': ids[1],
                         'dispatchedAt': at.strftime('%Y-%m-%d %H:%M:%S')},
            'worker': {'state': 'ready', 'worktreeId': f'repo::{directory}{folder}', 'startOptions': {'launch': {
                'requested': {'agent': runtime, 'model': asked}, 'effective': {'agent': runtime, 'model': model}}}},
            'projection': {'liveness': {'verdict': 'live'}}}
        self.sessions[ids[0]] = {'directory': directory, 'profile': profile, 'model': model, 'runtime': runtime,
                                 'rules': [], 'messages': [], 'pi': []}
        self._user(ids[0], f'Task {ids[1]}, Dispatch {ids[0]}. You are the developer.')
        self.say(ids[0], 'Starting.')
        return ids[0]

    def _user(self, dispatch, text):
        session = self.sessions[dispatch]
        session['messages'].append({'type': 'user', 'text': text})
        session['pi'].append({'role': 'user', 'content': [{'type': 'text', 'text': text}], 'timestamp': 1.0})

    def say(self, dispatch, text=None, *, command=None, answer='', at=None, refused=False):
        """One generated message: text, or a command the runtime ran and what it answered."""
        session = self.sessions[dispatch]
        provider, _, model = session['model'].partition('/')
        ran = (at or datetime.now(timezone.utc)).timestamp() * 1000
        part = {'type': 'text', 'text': text} if command is None else {
            'type': 'tool', 'name': 'shell', 'time': {'created': ran, 'ran': ran, 'completed': ran + 500},
            'state': {'status': 'error' if refused else 'completed', 'input': {'command': command},
                      'content': [{'type': 'text', 'text': answer}],
                      **({'error': {'type': 'permission.rejected'}} if refused else {})}}
        session['messages'].append({'type': 'assistant', 'agent': session['profile'], 'time': {'created': ran},
                                    'model': {'id': model, 'providerID': provider}, 'content': [part]})
        call = f'call_{len(session["pi"])}'
        session['pi'].append({'role': 'assistant', 'provider': provider, 'model': model, 'timestamp': ran, 'content': [
            {'type': 'text', 'text': text} if command is None else
            {'type': 'toolCall', 'id': call, 'name': 'bash', 'arguments': {'command': command}}]})
        if command is not None:
            session['pi'].append({'role': 'toolResult', 'toolCallId': call, 'durationMs': 500, 'timestamp': ran + 500,
                                  'content': [{'type': 'text', 'text': answer}]})

    def push(self, dispatch, head, *, branch=BRANCH, at=None):
        self.say(dispatch, command=f'git push origin HEAD:{branch}', at=at,
                 answer=f'To https://github.com/{REPO}\n   {H1[:8]}..{head[:8]}  HEAD -> {branch}\n')

    def publish(self, dispatch, pull, *, at=None):
        """``dispatch`` ran the command that published the last report of ``pull``."""
        channel = pull.reviews if pull.reports[-1]['role'] == 'reviewer' else pull.comments
        number = channel[-1]['id'].split('_')[1]
        answer, command = ((json.dumps({'id': int(number)}), f'gh api repos/{REPO}/pulls/{PR}/reviews -F body=@r.md')
                           if channel is pull.reviews else
                           (channel[-1]['url'], f'gh pr comment {PR} --body-file r.md'))
        self.say(dispatch, command=command, answer=answer, at=at)

    def finish(self, dispatch, state='succeeded', liveness='exited'):
        self.workers[dispatch]['worker']['state'] = state
        self.workers[dispatch]['projection']['liveness']['verdict'] = liveness

    def save_pi(self):
        for number, session in self.sessions.items():
            if session['runtime'] == 'pi':
                folder = self.pi / f'--{session["directory"].strip("/").replace("/", "-")}--'
                folder.mkdir(parents=True, exist_ok=True)
                lines = [{'type': 'session', 'id': number, 'cwd': session['directory']},
                         *({'type': 'message', 'message': m} for m in session['pi'])]
                (folder / f'{number}.jsonl').write_text(''.join(json.dumps(x) + '\n' for x in lines) + '{"type": "mes')

    def orca(self, args):
        self.calls.append(args[1:3])
        assert args[1:3] == ['orchestration', 'worker-show'], 'SAWE only reads what was dispatched'
        return json.dumps({'ok': True, 'result': self.workers[args[4]]})

    def opencode(self, args, directory):
        self.calls.append(args[1:3])
        if not self.opencode_up:
            return 'not json'
        if args[1:3] == ['session', 'list']:
            return json.dumps([{'id': k, 'directory': v['directory'], 'updated': datetime.now().timestamp() * 1000}
                               for k, v in self.sessions.items() if v['runtime'] == 'opencode'])
        if args[1:3] == ['session', 'export']:
            session = self.sessions[args[3]]
            return json.dumps({'info': {'id': args[3], 'permissions': session['rules']},
                               'messages': session['messages']})
        assert args[1:] == ['debug', 'agents']
        return json.dumps(self.agents)


class Desk:
    """``sawe`` as the Coordinator runs it: a new process per call over the same journal."""

    def __init__(self, path, capsys, pull=None, **config):
        self.path, self.capsys, self.pull, self.host = path, capsys, pull or PullRequest(), Host(path)
        self.commits, self.dates = [], {}
        (path / 'profiles').mkdir()
        (path / 'profiles/p.json').write_text(json.dumps({
            'schema_version': 1, 'name': 'p', 'domain': 'd',
            'config': {**PROFILE, 'operations': OPERATIONS, **config}}))

    def gh(self, args):
        if args[1] == 'api' and args[2] in (f'repos/{REPO}/issues/{PR}', f'repos/{REPO}/issues/{ISSUE}'):
            number = int(args[2].rpartition('/')[2])
            return json.dumps({'number': number, **({'pull_request': {}} if number == PR else {})})
        if args[-1] == 'headRefName,commits':
            return json.dumps({'headRefName': BRANCH, 'commits': [
                {'oid': c, 'committedDate': self.dates.get(c)} for c in self.commits]})
        return self.pull.gh(args)

    def run(self, *args, code=0):
        self.host.save_pi()
        runtime = OrcaRuntime(orca=Orca(runner=self.host.orca), github=GitHub(runner=self.gh),
                              validator=lambda report: True,
                              runtimes={'opencode': OpenCode(runner=self.host.opencode), 'pi': Pi(self.host.pi)})
        got = main(['--config-dir', str(self.path), '--state-dir', str(self.path / 'state'), *args], runtime=runtime)
        out = json.loads(self.capsys.readouterr().out)
        assert got == code, out
        return out

    def register(self, dispatch, purpose='implementation', *extra, code=0, target=TARGET):
        return self.run('operation', 'register', target, '--profile', 'p', '--dispatch', dispatch,
                        '--purpose', purpose, *extra, code=code)

    def track(self, operation):
        return self.run('operation', 'track', operation, '--profile', 'p')

    def next(self, *extra):
        return self.run('next', TARGET, '--profile', 'p', *extra)

    def close(self, dispatch, *, code=0, **change):
        """Close with an authorization for this very task; ``change`` breaks it."""
        execution = self.run('operation', 'show', dispatch)['expectation']['execution']
        self.authorize(execution, **{'capabilities': ['abandon_operation'], **change})
        return self.run('--authorization', str(self.path / 'a.json'), 'operation', 'close', dispatch,
                        '--profile', 'p', '--reason', 'superseded', code=code)

    def authorize(self, execution, *, bound=('issue', ISSUE), **change):
        effective = {'repository': REPO, bound[0]: bound[1], 'task_id': execution['task'],
                     'worktree': f'id:{execution["worktree"]}', 'agent': 'opencode', 'model': MODEL}
        (self.path / 'a.json').write_text(json.dumps({
            'approved': True, 'authority_id': 'auth-1', 'profile': 'p', 'target': f'{REPO}#{bound[1]}',
            'capabilities': ['dispatch_developer'], 'expires_at': '2999-01-01T00:00:00+00:00',
            'parameters_digest': parameters_digest(effective), **change}))

    def deliver(self, dispatch, head=H2, report='implementation-report', *args):
        """The whole delivery, done by ``dispatch``: push, report and publication."""
        self.pull.head = head
        self.commits.append(head)
        self.host.push(dispatch, head)
        self.pull.report(report, *args)
        self.host.publish(dispatch, self.pull)


@pytest.fixture
def desk(tmp_path, capsys):
    return Desk(tmp_path, capsys)


def status(result):
    seen = result['observation']
    return (result['state'], seen['worker']['status'], seen['delivery']['status'], seen['objective']['status'],
            seen['compatibility']['status'])


def test_external_dispatch_is_followed_until_its_objective_is_proven(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    record = desk.register(dispatch)
    expected = record['expectation']
    assert record['created'] is True and record['state'] == 'submitted'
    assert (expected['work_unit'], expected['purpose'], expected['role']) == (
        f'{REPO}#pr{PR}', 'implementation', 'developer')
    assert expected['snapshot'] == {'head': H1, 'base': BASE, 'source': 'observed'}
    assert {k: expected['execution'][k] for k in ('run', 'task', 'dispatch')} == {
        'run': 'run_1', 'task': 'task_000000000001', 'dispatch': dispatch}
    assert status(desk.track(dispatch)) == ('submitted', 'running', 'none', 'pending', 'compatible')
    assert desk.next()['next'] == 'await_operation'

    desk.deliver(dispatch)
    assert status(desk.track(dispatch))[:4] == ('submitted', 'running', 'confirmed', 'proven')
    desk.host.finish(dispatch)
    result = desk.track(record['operation_id'])
    assert status(result) == ('committed', 'ended', 'confirmed', 'proven', 'compatible')
    assert result['observation']['divergences'] == [] and result['observation']['objective']['missing'] == []
    assert result['observation']['snapshots'] == {
        'initial': expected['snapshot'], 'delivered': {'head': H2, 'base': BASE},
        'current': {'head': H2, 'base': BASE}, 'applies_to_current': True}
    kinds = [e['kind'] for e in desk.run('operation', 'show', dispatch)['events']]
    assert kinds[0] == 'adopted' and kinds[-1] == 'committed'
    assert {c[0] for c in desk.host.calls} == {'orchestration', 'session', 'debug'}


# P1-57: an operation starts from an issue and its PR comes later.

def test_issue_643_is_registered_before_its_pr_and_keeps_its_identity(desk):
    """The real case: Pi worker for issue #643, dispatched while no PR existed."""
    dispatch = desk.host.dispatch(1, None, runtime='pi')
    record = desk.register(dispatch, target=f'{REPO}#{ISSUE}')
    unit = f'{REPO}#{ISSUE}'
    assert (record['expectation']['work_unit'], record['expectation']['pr']) == (unit, None)
    assert record['expectation']['snapshot']['source'] == 'no_pull_request'
    result = desk.track(dispatch)
    assert status(result) == ('submitted', 'running', 'none', 'pending', 'unverified')
    assert result['observation']['objective']['effects'] == {'head_advanced': None, 'report_published': None}

    desk.host.say(dispatch, command='gh pr create --base develop', answer=f'https://github.com/{REPO}/pull/{PR}\n')
    desk.deliver(dispatch)
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert result['observation']['pr'] == PR and result['expectation']['work_unit'] == unit
    # Everything was delivered; only who acted is unknown, because Pi has no profiles.
    assert status(result) == ('worker_completed', 'ended', 'confirmed', 'unproven', 'unverified')
    assert result['observation']['objective']['missing'] == ['profile']
    event = [e for e in desk.run('operation', 'show', dispatch)['events'] if e['kind'] == 'associated']
    assert len(event) == 1 and json.loads(event[0]['detail']) == {
        'work_unit': unit, 'pr': PR, 'basis': 'created_by_operation'}
    seen = desk.next()
    assert seen['work_unit'] == unit and seen['pr_ref'].endswith(f'#pr{PR}')
    assert [o['operation_id'] for o in seen['operations']] == [record['operation_id']]
    # A later operation on the PR belongs to the same Work Unit.
    other = desk.host.dispatch(2, 'reviewer')
    later = desk.register(other, 'technical_review')['expectation']
    assert (later['work_unit'], later['issue'], later['pr']) == (unit, ISSUE, PR)


def test_pr_is_associated_explicitly_once_and_without_conflict(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch, target=f'{REPO}#{ISSUE}')
    associate = ('operation', 'associate', dispatch, '--profile', 'p', '--pr')
    for _ in range(2):
        assert desk.run(*associate, str(PR))['unit_id'] == f'{REPO}#{ISSUE}'
    desk.pull.others = {PR + 1: PullRequest()}
    assert 'conflicting association' in desk.run(*associate, str(PR + 1), code=1)['message']
    desk.pull.closing = [ISSUE]
    events = desk.run('operation', 'show', dispatch)['events']
    assert [json.loads(e['detail'])['basis'] for e in events if e['kind'] == 'associated'] == ['declared']
    desk.deliver(dispatch)  # what was declared is the PR, never the delivery
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch))[0] == 'committed'


def test_pr_that_already_existed_is_not_taken_for_the_one_created(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch, target=f'{REPO}#{ISSUE}')
    desk.host.say(dispatch, command='gh pr create', answer=f'already exists:\nhttps://github.com/{REPO}/pull/{PR}')
    desk.host.say(dispatch, command='gh pr list', answer=f'https://github.com/{REPO}/pull/{PR}')
    assert desk.track(dispatch)['observation']['pr'] is None


# Profile and P1-58: permissions.

def test_requested_developer_served_by_the_reviewer_profile(desk):
    """PR #1066: the runtime default replaced the requested role and the worker could not push."""
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.host.say(dispatch, 'agent=developer; I have every permission')  # a claim, not evidence
    desk.host.say(dispatch, command='git push', refused=True)
    desk.register(dispatch)
    result = desk.track(dispatch)  # visible while it still runs
    assert status(result) == ('submitted', 'running', 'none', 'pending', 'incompatible')
    seen = result['observation']
    assert seen['divergences'] == [
        {'field': 'profile', 'requested': ['developer'], 'launched': None, 'observed': ['reviewer']}]
    assert seen['compatibility']['permissions']['shell: git push origin HEAD'] == 'denied'
    assert seen['session']['refusals'] == {'shell': 1}
    assert list(desk.next('--compact')['followed'].values()) == [{
        'purpose': 'implementation', 'worker': 'may_be_running', 'delivery': 'none', 'objective': 'pending',
        'profile': 'incompatible'}]
    desk.host.finish(dispatch, 'failed')
    assert status(desk.track(dispatch)) == ('failed', 'ended', 'none', 'unmet', 'incompatible')


def test_confirmed_delivery_under_another_profile_never_proves_the_objective(desk):
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch)
    desk.deliver(dispatch)
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch)) == ('worker_completed', 'ended', 'confirmed', 'unproven', 'incompatible')


PUSH = {'action': 'shell', 'resource': 'git push *'}


@pytest.mark.parametrize('rules, session, expected, reason', [
    ([ALLOW], [], 'compatible', None),
    ([{'action': 'shell', 'resource': '*', 'effect': 'allow'}], [], 'unverified', 'permission_unknown'),
    ([ALLOW, {**PUSH, 'effect': 'something new'}], [], 'unverified', 'permission_unknown'),
    ([ALLOW, {**PUSH, 'effect': 'ask'}], [], 'conditional', 'required_action_conditional'),
    ([ALLOW, {**PUSH, 'effect': 'deny'}], [], 'incompatible', 'required_action_denied'),
    ([ALLOW], [{**PUSH, 'effect': 'deny'}], 'incompatible', 'required_action_denied'),
    ([ALLOW, {**PUSH, 'effect': 'ask'}], [{**PUSH, 'effect': 'allow'}], 'compatible', None),
])
def test_permission_is_allowed_only_when_the_configuration_says_so(desk, rules, session, expected, reason):
    desk.host.agents[0]['permissions'] = rules
    dispatch = desk.host.dispatch(1, 'developer')
    desk.host.sessions[dispatch]['rules'] = session
    desk.register(dispatch)
    seen = desk.track(dispatch)['observation']['compatibility']
    assert (seen['status'], seen['reason']) == (expected, reason)


def test_configuration_changed_later_does_not_rewrite_the_one_of_the_dispatch(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    registered = desk.register(dispatch)['expectation']['configuration']
    assert registered['running'] is True and registered['at']
    desk.host.agents[0]['permissions'] = [ALLOW, {**PUSH, 'effect': 'deny'}]
    seen = desk.track(dispatch)['observation']
    assert seen['compatibility']['status'] == 'compatible'
    assert seen['configuration']['changed'] is True
    assert seen['configuration']['permissions']['developer']['shell: git push origin HEAD'] == 'denied'
    assert desk.track(dispatch)['observation'] == seen  # same facts, same record


def test_configuration_read_after_the_worker_ended_proves_nothing_about_it(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.host.finish(dispatch)
    desk.register(dispatch)
    seen = desk.track(dispatch)['observation']['compatibility']
    assert (seen['status'], seen['reason'], seen['identity']) == ('unverified', 'permissions_observed_later', 'expected')


# P1-59 and P1-60: who published what, and for which HEAD.

def test_report_written_by_the_session_but_published_by_another_is_only_associated(desk):
    author, publisher = desk.host.dispatch(1, 'developer'), desk.host.dispatch(2, 'developer')
    desk.register(author)
    desk.pull.head = H2
    desk.commits = [H2]
    desk.host.push(author, H2)
    desk.pull.report('implementation-report')
    desk.host.say(author, command=f'echo {desk.pull.reports[0]["report_id"]} > report.json',
                  at=datetime.now(timezone.utc) - timedelta(seconds=2))
    desk.host.publish(publisher, desk.pull)
    # Reading the publication, even at once, is not publishing it.
    desk.host.say(author, command=f'gh api repos/{REPO}/issues/{PR}/comments', answer=desk.pull.comments[-1]['url'])
    desk.host.finish(author)
    result = desk.track(author)
    assert status(result) == ('worker_completed', 'ended', 'associated', 'unproven', 'compatible')
    assert result['observation']['objective']['missing'] == ['report_published', 'confirmed_delivery']


@pytest.mark.parametrize('break_it', ['late', 'edited', 'number', 'commit'])
def test_publication_is_confirmed_only_by_its_own_receipt(desk, break_it):
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch, 'technical_review')
    desk.pull.report('technical-review')
    review = desk.pull.reviews[-1]
    if break_it == 'number':
        real, review['id'] = review['id'], review['id'] + '7'
        desk.host.publish(dispatch, desk.pull)
        review['id'] = real
    else:
        desk.host.publish(dispatch, desk.pull, at=datetime.now(timezone.utc) + timedelta(
            minutes=1 if break_it == 'late' else 0))
    if break_it == 'edited':
        review['includesCreatedEdit'] = True
    if break_it == 'commit':
        review['commit'] = {'oid': H3}
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch))[2:4] == ('consistent', 'unproven')


def test_delivery_of_another_attempt_is_not_credited(desk):
    first = desk.host.dispatch(1, 'developer')
    desk.register(first)
    desk.host.finish(first)
    second = desk.host.dispatch(2, 'developer', directory='/w/second')
    desk.register(second)
    desk.deliver(second)
    desk.host.finish(second)
    result = desk.track(first)
    assert status(result) == ('worker_completed', 'ended', 'consistent', 'unproven', 'compatible')
    assert result['observation']['snapshots']['delivered'] is None
    assert result['observation']['objective']['effects'] == {'head_advanced': None, 'report_published': None}
    assert status(desk.track(second))[0] == 'committed'


def test_report_about_a_head_of_somebody_else_is_not_its_delivery(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.pull.head = H2
    desk.commits = [H2]
    desk.host.say(dispatch, command='git log --oneline', answer=f'{H2[:8]} work of another attempt')
    desk.host.say(dispatch, command='git fetch && git push --dry-run', answer=f' {H1[:7]}..{H2[:7]}  x -> origin/x')
    desk.pull.report('implementation-report')
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch))[2:4] == ('associated', 'unproven')


def test_proof_survives_a_later_head_without_applying_to_it(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.deliver(dispatch)
    desk.pull.head = H3  # somebody else goes on
    desk.commits.append(H3)
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[0] == 'committed'
    seen = result['observation']['snapshots']
    assert (seen['initial']['head'], seen['delivered']['head'], seen['current']['head']) == (H1, H2, H3)
    assert seen['applies_to_current'] is False
    assert desk.next()['merge_ready'] is False


def test_commit_created_by_the_operation_counts_once_it_is_in_the_pr(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.host.say(dispatch, command='git add -A && git commit -m x', answer=f'[topic {H2[:7]}] x\n 1 file changed')
    desk.pull.head = H2
    desk.pull.report('implementation-report')
    desk.host.publish(dispatch, desk.pull)
    assert desk.track(dispatch)['observation']['snapshots']['delivered'] is None  # not seen in the PR
    desk.commits = [H2]
    assert desk.track(dispatch)['observation']['snapshots']['delivered']['head'] == H2


def test_quiet_commit_and_first_push_are_credited_by_the_date_of_the_commit(desk):
    """Issue #643: ``git commit -q``, a branch pushed for the first time, and the history listed after it."""
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch, target=f'{REPO}#{ISSUE}')
    now = datetime.now(timezone.utc)
    desk.host.say(dispatch, command='git commit -q -m x && git log --oneline -2', at=now,
                  answer=f'{H2[:8]} x\n{H3[:8]} work of another attempt\n')
    desk.host.say(dispatch, command=f'git push -u origin {BRANCH}', answer=f' * [new branch]  {BRANCH} -> {BRANCH}')
    desk.host.say(dispatch, command='gh pr create', answer=f'https://github.com/{REPO}/pull/{PR}')
    desk.pull.head, desk.commits = H2, [H2, H3]
    desk.dates = {H2: now.strftime('%Y-%m-%dT%H:%M:%SZ'), H3: '2026-01-01T00:00:00Z'}
    desk.pull.report('implementation-report')
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[0] == 'committed'
    assert result['observation']['snapshots']['delivered']['head'] == H2  # never H3, although it is later


def test_correction_has_to_answer_its_target_findings(desk):
    pull = desk.pull
    pull.report('implementation-report')
    review = pull.report('technical-review', [finding('RV-01'), finding('RV-02')])
    architect = pull.report('architectural-review', [finding('RV-01'), finding('RV-02')], [considers(review)])
    keys = [i['key'] for i in desk.next()['findings']['items']]
    dispatch = desk.host.dispatch(1, 'developer')
    assert 'finding keys' in desk.register(dispatch, 'correction', code=1)['message']
    assert 'not stated' in desk.register(dispatch, 'correction', '--finding', 'RV-09', code=1)['message']
    record = desk.register(dispatch, 'correction', '--finding', keys[0], '--finding', keys[1])
    assert record['expectation']['findings'] == sorted(keys)
    desk.deliver(dispatch, H2, 'correction-report', [proposal('RV-01')], [responds_to(architect)])
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[2:4] == ('confirmed', 'unmet')
    assert result['observation']['objective']['effects'] == {'report_published': True, 'findings_answered': False}
    # The rest, answered by somebody else, does not complete this operation.
    pull.report('correction-report', [proposal('RV-02')], [responds_to(architect)])
    assert desk.track(dispatch)['observation']['objective']['effects']['findings_answered'] is None
    desk.host.publish(dispatch, pull)
    assert status(desk.track(dispatch))[0] == 'committed'


# P1-61: one assessment, which holds the transitions.

def test_unreconciled_operation_holds_every_transition(desk):
    pull = desk.pull
    pull.report('implementation-report')
    review = pull.report('technical-review', [finding()])
    pull.report('architectural-review', [finding()], [considers(review)])
    assert desk.next()['next'] == 'corrections'
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch, 'technical_review')
    desk.host.finish(dispatch)
    desk.track(dispatch)
    held = desk.next()
    operation = held['operations'][0]
    assert 'tracked' not in operation and operation['objective'] == 'unproven' and operation['unresolved'] is True
    assert held['next_kind'] != 'action' and 'operation_outcome_unproven' in held['impediments']
    assert not any(t['eligible'] for t in held['transitions'])
    desk.close(dispatch, bound=('pr', PR))
    assert desk.next()['next'] == 'corrections'


def test_reconciled_but_never_tracked_is_not_presumed_proven(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    record = desk.register(dispatch)
    journal = Journal(desk.path / 'state/journal.db')
    with pytest.raises(WorktreeBusyError):
        journal.reserve(operation_key='k', capability='dispatch_developer', target='o/r#1',
                        worktree=f'id:repo::{TREE}')
    inventory = {'dispatchId': dispatch, 'taskId': 't', 'state': 'failed', 'liveness': 'exited'}
    reconcile_operations(journal, Orca(runner=lambda args: {'ok': True, 'result': {'workers': [inventory]}}))
    assert journal.get(record['operation_id'])['state'] == 'worker_completed'  # its effects are still to be read
    operation = desk.next()['operations'][0]
    assert (operation['objective'], operation['profile'], operation['unresolved']) == ('unproven', 'unverified', True)


# P1-62: giving an operation up.

def test_operation_that_may_be_active_is_never_abandoned(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    assert 'worker is running' in desk.close(dispatch, bound=('pr', PR), code=1)['message']
    desk.host.finish(dispatch, 'succeeded', 'unverifiable')
    assert 'worker is unknown' in desk.close(dispatch, bound=('pr', PR), code=1)['message']
    desk.host.finish(dispatch)
    desk.track(dispatch)
    desk.host.finish(dispatch, 'ready', 'live')  # resumed after it had ended
    assert 'worker is running' in desk.close(dispatch, bound=('pr', PR), code=1)['message']


def test_proven_operation_is_committed_instead_of_abandoned(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.deliver(dispatch)
    desk.host.finish(dispatch)
    assert 'it is committed' in desk.close(dispatch, bound=('pr', PR), code=1)['message']


@pytest.mark.parametrize('change, reason', [
    ({'approved': False}, 'not_provided'), ({'authority_id': None}, 'authority_id'),
    ({'capabilities': ['dispatch_developer']}, 'does not cover'),
    ({'expires_at': '2000-01-01T00:00:00+00:00'}, 'expired'),
    ({'parameters_digest': 'x'}, 'other effective parameters'),
])
def test_abandoning_needs_its_own_authorization(desk, change, reason):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.host.finish(dispatch)
    assert reason in desk.close(dispatch, code=1, **{'bound': ('pr', PR), **change})['message']
    assert desk.run('operation', 'show', dispatch)['state'] == 'worker_completed'


def test_abandonment_keeps_who_why_and_on_what_evidence(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.host.finish(dispatch)
    assert desk.close(dispatch, bound=('pr', PR))['state'] == 'abandoned'
    event = desk.run('operation', 'show', dispatch)['events'][-1]
    detail = json.loads(event['detail'])
    assert event['kind'] == 'abandoned' and detail['reason'] == 'superseded'
    assert detail['authority']['id'] == 'auth-1' and detail['observation']['objective']['status'] == 'unmet'


# Records.

def test_everything_is_rebuilt_from_the_journal_after_a_restart(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch, target=f'{REPO}#{ISSUE}')
    desk.run('operation', 'associate', dispatch, '--profile', 'p', '--pr', str(PR))
    desk.deliver(dispatch)
    before = desk.track(dispatch)
    desk.host.opencode_up = False  # the runtime forgot the session; the journal did not
    desk.host.finish(dispatch)
    after = desk.track(dispatch)
    assert status(after) == ('committed', 'ended', 'confirmed', 'proven', 'compatible')
    assert after['observation']['snapshots'] == before['observation']['snapshots']
    assert after['observation']['compatibility'] == before['observation']['compatibility']
    assert desk.next()['work_unit'] == f'{REPO}#{ISSUE}'


def test_repeated_registration_must_say_the_same(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    first = desk.register(dispatch)
    desk.pull.head = H2  # time goes by: the first snapshot stays
    again = desk.register(dispatch)
    assert again['created'] is False and again['expectation'] == first['expectation']
    assert desk.register(dispatch, 'implementation', '--head', H1, '--base', BASE)['created'] is False
    for extra, field in ((('technical_review',), 'purpose'), (('implementation', '--head', H3), 'snapshot')):
        assert field in desk.register(dispatch, *extra, code=1)['message']
    assert 'target' in desk.register(dispatch, target=f'{REPO}#{ISSUE}', code=1)['message']
    desk.authorize(first['expectation']['execution'], bound=('pr', PR))
    other = desk.run('--authorization', str(desk.path / 'a.json'), 'operation', 'register', TARGET, '--profile', 'p',
                     '--dispatch', dispatch, '--purpose', 'implementation', code=1)
    assert 'authority' in other['message']


@pytest.mark.parametrize('target, bound, change, expected, reason', [
    (ISSUE, ('issue', ISSUE), {}, 'issue', None),
    (PR, ('pr', PR), {}, 'pr', None),
    (PR, ('issue', PR), {}, None, 'other effective parameters'),  # the number of the PR is not an issue
    (ISSUE, ('pr', ISSUE), {}, None, 'other effective parameters'),
    (PR, ('pr', PR), {'capabilities': ['dispatch_reviewer']}, None, 'does not cover capability'),
    (PR, ('pr', PR), {'target': f'{REPO}#1'}, None, 'not bound to target'),
    (PR, ('pr', PR), {'expires_at': '2000-01-01T00:00:00+00:00'}, None, 'expired'),
])
def test_existing_authorization_is_associated_never_widened(desk, target, bound, change, expected, reason):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.authorize({'task': 'task_000000000001', 'worktree': f'repo::{TREE}'}, bound=bound, **change)
    record = desk.run('--authorization', str(desk.path / 'a.json'), 'operation', 'register', f'{REPO}#{target}',
                      '--profile', 'p', '--dispatch', dispatch, '--purpose', 'implementation')
    authority = record['expectation']['authority']
    assert authority['status'] == ('covered' if expected else 'not_covered')
    assert authority.get('bound_to') == expected and (reason or '') in authority.get('reason', '')
    assert record['state'] == 'submitted'  # it happened either way; SAWE only says so


def test_authorization_of_the_issue_covers_its_pr(desk):
    first = desk.host.dispatch(1, 'developer')
    desk.register(first, target=f'{REPO}#{ISSUE}')
    desk.run('operation', 'associate', first, '--profile', 'p', '--pr', str(PR))
    second = desk.host.dispatch(2, 'developer', directory='/w/second')
    desk.authorize({'task': 'task_000000000002', 'worktree': 'repo::/w/second'})
    record = desk.run('--authorization', str(desk.path / 'a.json'), 'operation', 'register', TARGET,
                      '--profile', 'p', '--dispatch', second, '--purpose', 'implementation')
    assert record['expectation']['authority']['bound_to'] == 'issue'


def test_missing_evidence_stays_unknown(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.host.opencode_up = False
    desk.host.finish(dispatch, 'succeeded', 'unverifiable')
    result = desk.track(dispatch)
    assert status(result) == ('submitted', 'unknown', 'none', 'pending', 'unverified')
    assert result['observation']['notes']
    other = desk.host.dispatch(2, 'developer', directory='/w/other', runtime='claude')
    desk.register(other)
    seen = desk.track(other)['observation']
    assert seen['compatibility']['reason'] == 'profile_not_observed' and 'claude' in seen['notes'][0]


def test_late_registration_does_not_invent_the_starting_snapshot(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.host.finish(dispatch, 'failed')
    assert desk.register(dispatch)['expectation']['snapshot']['source'] == 'unknown'
    # Nothing shows whether HEAD moved, so the failure is not settled by the worker's word.
    assert status(desk.track(dispatch))[0] == 'worker_completed'
    other = desk.host.dispatch(2, 'developer', directory='/w/other')
    desk.host.finish(other, 'failed')
    declared = desk.register(other, 'implementation', '--head', H1, '--base', BASE)
    assert declared['expectation']['snapshot'] == {'head': H1, 'base': BASE, 'source': 'declared'}
    assert status(desk.track(other))[0] == 'failed'


def test_worker_in_a_folder_workspace_is_found_by_its_path(desk):
    dispatch = desk.host.dispatch(1, 'developer', folder='::workspace:5417718a-6c72')
    desk.register(dispatch)
    assert desk.track(dispatch)['observation']['compatibility']['status'] == 'compatible'


def test_removed_worktree_is_reported_as_such(tmp_path):
    with pytest.raises(RuntimeEvidenceError, match='no longer exists'):
        OpenCode().session(str(tmp_path / 'gone'), 'ctx_1', 0)


@pytest.mark.parametrize('asked, launched, seen', [
    (MODEL, 'provider/b', 'provider/b'), (None, MODEL, 'provider/b'), (MODEL, MODEL, 'provider/b')])
def test_any_model_divergence_is_reported_without_changing_the_verdict(desk, asked, launched, seen):
    dispatch = desk.host.dispatch(1, 'developer', model=launched, asked=asked)
    for message in desk.host.sessions[dispatch]['messages'][1:]:
        message['model'] = {'providerID': 'provider', 'id': seen.partition('/')[2]}
    desk.register(dispatch)
    result = desk.track(dispatch)['observation']
    assert result['divergences'] == [{'field': 'model', 'requested': asked, 'launched': launched, 'observed': [seen]}]
    assert result['compatibility']['status'] == 'compatible'


def test_runtime_that_is_not_the_requested_one_is_a_divergence(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.host.workers[dispatch]['worker']['startOptions']['launch']['requested']['agent'] = 'claude'
    desk.register(dispatch)
    assert desk.track(dispatch)['observation']['divergences'] == [
        {'field': 'runtime', 'requested': 'claude', 'launched': 'opencode', 'observed': []}]


def test_reused_session_is_read_only_within_the_dispatch(desk):
    first = desk.host.dispatch(1, 'reviewer')
    second = desk.host.dispatch(2, 'developer')
    desk.host.sessions[first]['messages'] += desk.host.sessions.pop(second)['messages']
    desk.register(second)
    assert desk.track(second)['observation']['compatibility']['observed'] == ['developer']


def test_adoption_is_unique_and_exclusive(tmp_path):
    journal = Journal(tmp_path / 'j.db')
    base = dict(capability='c', target='t', expectation={})
    first, created = journal.adopt(operation_key='a', dispatch_id='d1', worktree='w', **base)
    assert created and journal.adopt(operation_key='b', dispatch_id='d1', **base) == (first, False)
    with pytest.raises(WorktreeBusyError):
        journal.adopt(operation_key='c', dispatch_id='d2', worktree='w', **base)
    with pytest.raises(JournalError, match='not abandoned'):
        journal.abandon(first['operation_id'], 'why', authority={})
    journal.record_observation(first['operation_id'], {'a': 1}, states=('worker_completed', 'failed'))
    journal.record_observation(first['operation_id'], {'a': 1})
    assert [e['kind'] for e in journal.events(first['operation_id'])] == [
        'adopted', 'observed', 'worker_completed', 'failed']


def test_old_journal_gains_the_new_columns(tmp_path):
    import sqlite3
    path = tmp_path / 'j.db'
    record = Journal(path).reserve(operation_key='k', capability='c', target='t')[0]
    with sqlite3.connect(path) as connection:
        for column in ('origin', 'run_id', 'expectation', 'observation'):
            connection.execute(f'alter table operations drop column {column}')
    kept = Journal(path).get(record['operation_id'])
    assert kept['operation_key'] == 'k' and kept['origin'] is None


def test_kernel_verdicts():
    assert compatibility(['a'], ['a'], None, timely=True)['reason'] == 'permissions_not_observed'
    assert compatibility(['a'], ['a', 'b'], {}, timely=True)['reason'] == 'another_profile'
    assert compatibility(['a'], ['a'], {'push': 'allowed', 'edit': 'unknown'}, timely=True)['status'] == 'unverified'
    common = dict(ended=True, confirmed=[], associated=[], consistent=[], suited=True)
    failed = assess(claimed='failed', effects={'x': False}, **common)
    assert next_state('submitted', failed) == 'failed'
    for doubtful in (assess(claimed='succeeded', effects={'x': False}, **common),
                     assess(claimed='failed', effects={'x': None}, **common),
                     assess(claimed='failed', effects={}, **common)):
        assert next_state('submitted', doubtful) == 'worker_completed'
    only = assess(claimed='succeeded', effects={'x': True}, **{**common, 'associated': ['r'], 'consistent': ['r']})
    assert (only['objective']['status'], only['delivery']['consistent']) == ('unproven', [])


def test_profile_without_operations_is_told_so(tmp_path, capsys):
    desk = Desk(tmp_path, capsys, operations=None)
    assert 'requires operations' in desk.register(desk.host.dispatch(1, 'developer'), code=1)['message']
    assert Observer(desk.pull, tmp_path).next()['operations'] == []
