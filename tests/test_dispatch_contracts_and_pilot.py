"""Trail D, phase 2 (#49): a dispatch that records what it has to achieve, and the dedicated host that makes it.

T1 to T12 are the cases of its acceptance checklist; the architect of #55 (``dispatch_architect``, for
``architectural_review`` and ``reassessment``) has its own, ``test_55_T1`` to ``test_55_T6``, at the end; T7 is in guard_test.rego, T8 the CI. Orca and GitHub are simulated: no worker is launched and nothing
reaches GitHub. Every dispatch goes through ``dispatch_pilot.pilot_main``, the real ``sawe.cli.main`` and the policy of
the fixture pilot profile; the publication of the review, through ``review_pilot.pilot_main`` the same way.
"""
import hashlib
import importlib.util
import json
import shutil
import sqlite3
from pathlib import Path

import pytest

from acp_fixtures import BASE, H1, H2, H3, PR, REPO, finding
from orca_fixtures import Knows, not_materialized, of_run, retained, shown, transferred, worker, workers_answer
from sawe import coordination
from sawe.authorization import parameters_digest
from sawe.effect_verification import RULES as KERNEL
from sawe.engine import Action
from sawe.journal import Journal, JournalError
from sawe_dev.context import operation as projected_operation
from sawe_dev.effect_verification import reviews
from sawe_dev.operations import describe, is_followed
from sawe_orca import adapter, cli as default_cli, dispatch_pilot, publishing, review_pilot
from sawe_orca.adapter import ATTESTATIONS, OrcaDomain, PurposedDispatch, operation_key, reconcile_operations
from sawe_orca.dispatch_pilot import DispatchPilotExtension, pilot_main, pilot_runtime
from sawe_orca.github import GitHub, GitHubError
from sawe_orca.orca import Inventory, Orca, OrcaUnreachable
from sawe_orca.runtime import OrcaRuntime
from test_acquisition import hall_profile
from test_documents import needs_opa
from test_managed import ISSUE, MODEL, OPERATIONS, TARGET, TREE
from test_review_pilot import TOKEN, Wire
from test_review_receipt import COMMITTED, Press, told, written

ROOT = Path(__file__).parents[1]
FIXTURE = ROOT / 'tests/fixtures/domains/orca-pilot'
TASK, SELECTOR, AGENT = 'task_0000000000aa', f'id:repo::{TREE}', 'opencode'
ISSUE_TARGET = f'{REPO}#{ISSUE}'
CLP = {'sawe.contracts': '1ba2fa92a3f0', 'sawe.witnesses': '4450351aa308', 'sawe_dev.attribution': '8bb2b46d7040',
       'sawe_dev.realization': 'e0b548520c23'}


def material(purpose='technical_review', *, kind='pr', number=PR, head=H1, base=BASE, findings=(), **change):
    """What a human authorizes, written here on its own: the digest has to be of exactly this."""
    found = {'repository': REPO, kind: number, 'purpose': purpose, 'task_id': TASK, 'worktree': SELECTOR, 'agent': AGENT,
             'model': MODEL, **({'head': head, 'base': base} if kind == 'pr' else {}),
             **({'findings': sorted(set(findings))} if purpose == 'correction' else {})}
    return {**found, **change}


def argv(purpose='technical_review', target=TARGET, *, head=H1, base=BASE, findings=(), live=True, **change):
    asked = {'--purpose': purpose, '--task': TASK, '--worktree': SELECTOR, '--agent': AGENT, '--model': MODEL, **change}
    return [target, *(x for k, v in asked.items() for x in (k, v)), *(x for f in findings for x in ('--finding', f)),
            *(['--head', head, '--base', base] if head else []), *(['--live'] if live else [])]


class Yard(Press):
    """A press whose Orca also lists its workers and starts them, and a host that keeps its own files."""

    def __init__(self, path, capsys):
        super().__init__(path, capsys)
        domain = path / 'domains/d'
        shutil.copy(FIXTURE / 'policies/guard.rego', domain / 'guard.rego')
        fixture = json.loads((FIXTURE / 'domain.json').read_text())
        (domain / 'domain.json').write_text(json.dumps({**fixture, 'name': 'd', 'policy': {
            'file': 'guard.rego', 'query': fixture['policy']['query']}}))
        (path / 'host').mkdir()
        self.grant = path / 'host/authorization.json'
        self.started, self.extra, self.scope = [], [], 'all'
        self.reshape = lambda receipt: receipt
        self.moved, self.shows = None, 0  # what the worktree becomes once it was shown to be observed and to be reserved
        self.bound, self.tasks = 'run_1', [TASK]  # the Run of the terminal of the host, and its tasks
        self.serves = 'reviewer'  # the agent profile the started worker is served with

    def orca(self, args):
        call = args[1:3]
        if call == ['orchestration', 'worker-list']:
            self.asked.append(tuple(args[1:]))
            listed = [worker(d, w['worker']['state'], w['projection']['liveness']['verdict'], w['dispatch']['taskId'])
                      for d, w in self.host.workers.items()] + self.extra
            return workers_answer(args, listed, scope=self.scope)
        if call in (['orchestration', 'run-current'], ['orchestration', 'task-list']):
            self.asked.append(tuple(args[1:]))
            return of_run(args, self.bound, self.tasks)
        if call == ['orchestration', 'worker-start']:
            self.asked.append(tuple(args[1:]))
            self.started.append(args)
            given = lambda name: args[args.index(name) + 1]  # noqa: E731
            dispatch = self.host.dispatch(100 + len(self.started), self.serves, model=given('--model'), asked=given('--model'))
            record = self.host.workers[dispatch]
            record['dispatch']['taskId'] = given('--task')
            told = {'dispatchId': dispatch, 'taskId': given('--task'), 'runId': record['dispatch']['runId'],
                    'dispatch': {'id': dispatch, 'runId': record['dispatch']['runId'],
                                 'dispatchedAt': record['dispatch']['dispatchedAt']},
                    'worker': {'startOptions': json.loads(json.dumps(record['worker']['startOptions']))}}
            return {'ok': True, 'result': self.reshape(told)}
        if call == ['worktree', 'show'] and args[4].partition(':')[0] in ('id', 'identity'):
            self.asked.append(tuple(args[1:]))
            answer = shown(args, self.trees)
            self.shows += 1
            if self.moved and self.shows > 1:
                self.trees = [{**t, **self.moved} for t in self.trees]
            return answer
        return super().orca(args)

    def authorize(self, capability='dispatch_reviewer', target=TARGET, asked=None, **change):
        grant = {'approved': True, 'authority_id': 'human-1', 'expires_at': '2999-01-01T00:00:00Z', 'profile': 'p',
                 'target': target, 'capabilities': [capability],
                 'parameters_digest': parameters_digest(asked or material()), **dict.fromkeys(ATTESTATIONS, True)}
        grant.update(change)
        self.grant.write_text(json.dumps({k: v for k, v in grant.items() if v is not DROP}))

    def runtime(self, capabilities=dispatch_pilot.CAPABILITIES):
        """With agents that list the model that is asked for: one whose list is not read is told of (#116)."""
        found = pilot_runtime(REPO, capabilities=capabilities, **self.transports(), validator=self.validate, runtimes={})
        found.model_readers = dict.fromkeys((AGENT, 'claude', 'antigravity'), Knows(MODEL))
        return found

    def dispatch(self, *args, capabilities=dispatch_pilot.CAPABILITIES, runtime=None):
        runtime = runtime or self.runtime(capabilities)
        code = pilot_main(list(args), config_dir=self.path, state_dir=self.path / 'state', authorization=self.grant,
                          profile='p', repository=REPO, runtime=runtime)
        return code, json.loads(self.capsys.readouterr().out)

    def reviewed(self, **kwargs):
        """A reviewer dispatched on the PR, as the host does it."""
        self.authorize(**kwargs)
        code, out = self.dispatch(*argv())
        assert code == 0 and out['status'] == 'submitted', out
        return out['receipt']['dispatchId']

    def publish(self, dispatch, body):
        """The review of that operation, through the host of the R21 pilot."""
        grant = self.path / 'host/publish.json'
        grant.write_text(json.dumps(self.authorization(dispatch, body)))
        text = self.path / 'host/review.md'
        text.write_text(body, encoding='utf-8')
        runtime = review_pilot.pilot_runtime(REPO, lambda: TOKEN, **self.transports(), validator=self.validate,
                                             runtimes={}, send=Wire(self))
        code = review_pilot.pilot_main([TARGET, '--operation', dispatch, '--body-file', str(text), '--live'],
                                       config_dir=self.path, state_dir=self.path / 'state', authorization=grant,
                                       profile='p', repository=REPO, credential=lambda: TOKEN, runtime=runtime)
        return code, json.loads(self.capsys.readouterr().out)

    def record(self, dispatch):
        return self.journal.by_dispatch(dispatch, 'orca')

    def expected(self, dispatch):
        return json.loads(self.record(dispatch)['expectation'])

    def with_config(self, **config):
        path = self.path / 'profiles/p.json'
        profile = json.loads(path.read_text())
        profile['config'].update(config)
        path.write_text(json.dumps(profile))


DROP = object()


@pytest.fixture
def yard(tmp_path, capsys):
    return Yard(tmp_path, capsys)


def journal_state(yard):
    """The journal as bytes, and how many units and operations it has."""
    path = yard.path / 'state/journal.db'
    with sqlite3.connect(path) as db:
        counts = tuple(db.execute(f'select count(*) from {t}').fetchone()[0] for t in ('units', 'operations'))
    return hashlib.sha256(path.read_bytes()).hexdigest(), counts


def known_finding(yard):
    yard.pull.report('technical-review', [finding('RV-01')])
    key, = [f['key'] for f in yard.next()['findings']['items']]
    return key


# T1: a developer dispatched with its purpose ---------------------------------------------------------------

@needs_opa
def test_T1_an_implementation_from_an_issue_records_what_it_has_to_achieve(yard):
    yard.authorize('dispatch_developer', ISSUE_TARGET, material('implementation', kind='issue', number=ISSUE))
    code, out = yard.dispatch(*argv('implementation', ISSUE_TARGET, head=None))
    assert code == 0 and out['status'] == 'submitted', out
    dispatch = out['receipt']['dispatchId']
    record, expected = yard.record(dispatch), yard.expected(dispatch)
    assert (record['state'], record['origin'], record['capability']) == ('submitted', None, 'dispatch_developer')
    assert record['resource'] and is_followed(record)
    assert (expected['purpose'], expected['writes'], expected['issue'], expected['pr']) == ('implementation', True, ISSUE, None)
    assert expected['snapshot'] == {'head': None, 'base': None, 'source': 'no_pull_request'}
    assert expected['authority'] == {'status': 'covered', 'id': 'human-1', 'expires_at': '2999-01-01T00:00:00Z', 'bound_to': 'issue'}
    assert expected['execution']['dispatch'] == dispatch and expected['execution']['worktree'] == f'repo::{TREE}'
    assert 'contract' not in expected and isinstance(expected['started_at'], float)


@needs_opa
def test_T1_an_implementation_on_a_pr_freezes_its_revisions(yard):
    yard.authorize('dispatch_developer', asked=material('implementation'))
    code, out = yard.dispatch(*argv('implementation'))
    assert code == 0, out
    expected = yard.expected(out['receipt']['dispatchId'])
    assert expected['snapshot'] == {'head': H1, 'base': BASE, 'source': 'observed'} and expected['authority']['bound_to'] == 'pr'


@needs_opa
def test_T1_a_correction_names_findings_that_are_stated_on_the_pr(yard):
    key = known_finding(yard)
    yard.authorize('dispatch_developer', asked=material('correction', findings=[key]))
    code, out = yard.dispatch(*argv('correction', findings=[key]))
    assert code == 0, out
    expected = yard.expected(out['receipt']['dispatchId'])
    assert (expected['purpose'], expected['findings'], expected['effects']) == ('correction', [key], ['report_published', 'findings_answered'])


@needs_opa
def test_T1_a_second_writer_on_the_same_worktree_is_refused(yard):
    yard.authorize('dispatch_developer', ISSUE_TARGET, material('implementation', kind='issue', number=ISSUE))
    assert yard.dispatch(*argv('implementation', ISSUE_TARGET, head=None))[0] == 0
    yard.authorize('dispatch_developer', asked=material('implementation'))
    code, out = yard.dispatch(*argv('implementation'))
    assert code == 1 and out['type'] == 'ResourceBusyError' and len(yard.started) == 1


# T2: a reviewer, with the contract of its purpose ---------------------------------------------------------

@needs_opa
def test_T2_a_reviewer_binds_its_contract_with_its_receipt_without_a_new_schema(yard):
    dispatch = yard.reviewed()
    record, expected = yard.record(dispatch), yard.expected(dispatch)
    assert (record['state'], record['resource'], record['dispatch_id']) == ('submitted', None, dispatch)
    assert (expected['purpose'], expected['writes'], expected['role']) == ('technical_review', False, 'reviewer')
    binding = expected['contract']['binding']
    assert binding['execution'] == f'orca:{dispatch}' and binding['operation'] == record['operation_key']
    assert (binding['pr'], binding['snapshot']) == (PR, {'head': H1, 'base': BASE})
    assert (expected['contract']['id'], expected['contract']['version']) == ('dev.technical-review', 1)
    assert not reviews.unsupported(expected['contract'])
    with sqlite3.connect(yard.path / 'state/journal.db') as db:
        assert db.execute('pragma user_version').fetchone()[0] == 1
    events = [e['kind'] for e in yard.journal.events(record['operation_id'])]
    assert events == ['intended', 'attempt', 'submitted']


@needs_opa
def test_T2_looking_writes_nothing(yard):
    yard.journal  # the journal of the host exists already
    yard.authorize()
    before = journal_state(yard)
    code, out = yard.dispatch(*argv(live=False))
    assert (code, out) == (0, {'status': 'observed', 'allowed': True})
    assert journal_state(yard) == before and yard.started == []


@needs_opa
def test_T2_the_worktree_is_verified_again_right_before_the_start(yard):
    yard.authorize()
    yard.moved = {'hostId': 'elsewhere', 'identity': None}
    code, out = yard.dispatch(*argv())
    assert code == 1 and 'no longer the worktree' in out['message'] and yard.started == []
    assert yard.journal.by_key(PurposedKey.of(yard))['state'] == 'not_committed'


class PurposedKey:
    @staticmethod
    def of(yard, purpose='technical_review', kind='pr'):
        return coordination.operation_key(f'dispatch_{"reviewer" if purpose == "technical_review" else "developer"}',
                                          TARGET if kind == 'pr' else ISSUE_TARGET,
                                          {'purpose': purpose, **({'head': H1, 'base': BASE, 'findings': []} if kind == 'pr' else {})})


# T3: dispatched, published, proven ------------------------------------------------------------------------

def digests():
    modules = {m.name: m for m in [*KERNEL.modules, *reviews.JUDGMENT.modules]}
    spec = importlib.util.spec_from_file_location('documents_demo_t3', ROOT / 'examples/documents/documents_demo.py')
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    return ({name: hashlib.sha256(m.file.read_bytes()).hexdigest()[:12] for name, m in modules.items()},
            reviews.JUDGMENT.conclude([], ()).trace['digest'][:12], demo.RULES.conclude([], ()).trace['digest'][:12])


@needs_opa
def test_T3_dispatched_by_the_pilot_published_by_the_other_and_tracked_until_proven(yard):
    assert digests() == (CLP, '392c6d67dfd4', '52b72b0a436c')
    dispatch = yard.reviewed()
    code, out = yard.publish(dispatch, written())
    assert code == 0 and out['receipt']['outcome'] == 'answered' and len(yard.posted) == 1
    assert told(yard.ends(dispatch)) == COMMITTED
    assert len(yard.started) == 1 and digests() == (CLP, '392c6d67dfd4', '52b72b0a436c')


# T4: what does not authorize, or is not this dispatch, is refused -----------------------------------------------

@needs_opa
@pytest.mark.parametrize('change, reason', [
    ({'expires_at': '2000-01-01T00:00:00Z'}, 'UNAUTHORIZED_TARGET'),
    ({'expires_at': '2999-01-01T00:00:00'}, 'UNAUTHORIZED_TARGET'),                    # no timezone
    ({'authority_id': DROP}, 'UNAUTHORIZED_TARGET'),
    ({'authority_id': ''}, 'UNAUTHORIZED_TARGET'),
    ({'approved': False}, 'UNAUTHORIZED_TARGET'),
    ({'parameters_digest': parameters_digest(material(model='other/model'))}, 'UNAUTHORIZED_TARGET'),
    ({'target': f'{REPO}#9'}, 'UNAUTHORIZED_TARGET'),
    ({'capabilities': ['dispatch_developer']}, 'UNAUTHORIZED_TARGET'),
    *(({field: 'x'}, 'UNAUTHORIZED_TARGET') for field in adapter.PURPOSED_OPERATIONAL),
    ({ATTESTATIONS[0]: DROP}, 'LAUNCH_BUDGET_UNVERIFIED'),
    ({ATTESTATIONS[1]: False}, 'MODEL_OR_ACCOUNT_UNVERIFIED'),
    ({ATTESTATIONS[2]: 'yes'}, 'DEPENDENCIES_OR_WORKTREE_UNVERIFIED')])
def test_T4_an_authorization_that_is_not_for_this_dispatch_is_denied(yard, change, reason):
    yard.authorize(**change)
    code, out = yard.dispatch(*argv())
    assert code == 2 and out['status'] == 'denied' and reason in out['reasons'], out
    assert yard.started == []


def test_T4_a_profile_that_attests_is_refused(yard):
    yard.with_config(**{ATTESTATIONS[0]: True})
    yard.authorize()
    code, out = yard.dispatch(*argv())
    assert code == 1 and 'belong to the authorization file' in out['message'] and yard.started == []


@needs_opa
@pytest.mark.parametrize('moved', ['head', 'base'])
def test_T4_revisions_that_moved_are_not_the_ones_authorized(yard, moved):
    yard.authorize()
    setattr(yard.pull, moved, H3)
    code, out = yard.dispatch(*argv())
    assert code == 2 and 'SNAPSHOT_NOT_CURRENT' in out['reasons'] and yard.started == []


@needs_opa
def test_T4_revisions_that_move_after_the_policy_are_seen_before_the_start(yard, monkeypatch):
    yard.authorize()
    checked = PurposedDispatch._recheck

    def moving(self, *args):
        yard.pull.head = H2
        return checked(self, *args)
    monkeypatch.setattr(PurposedDispatch, '_recheck', moving)
    code, out = yard.dispatch(*argv())
    assert code == 1 and 'no longer at the revisions' in out['message'] and yard.started == []


@needs_opa
@pytest.mark.parametrize('how', ['issue', 'closed', 'merged', 'other repository'])
def test_T4_a_reviewer_is_dispatched_only_on_an_open_pr_of_the_repository(yard, how):
    if how == 'issue':
        yard.authorize(target=ISSUE_TARGET, asked=material(kind='issue', number=ISSUE))
        code, out = yard.dispatch(*argv(target=ISSUE_TARGET, head=None))
        assert code == 2 and {'UNAUTHORIZED_TARGET', 'PR_NOT_OPEN'} <= set(out['reasons'])
    elif how == 'other repository':
        yard.authorize()
        code, out = yard.dispatch(*argv(target=f'other/repo#{PR}'))
        assert (code, out['type']) == (1, 'Refused')
    else:
        yard.pull.state = 'CLOSED' if how == 'closed' else 'MERGED'
        yard.authorize()
        code, out = yard.dispatch(*argv())
        assert code == 2 and 'PR_NOT_OPEN' in out['reasons']
    assert yard.started == []


@needs_opa
@pytest.mark.parametrize('findings', [['RV-99'], []])
def test_T4_a_correction_of_findings_nobody_stated_is_not_dispatched(yard, findings):
    known_finding(yard)
    yard.authorize('dispatch_developer', asked=material('correction', findings=findings))
    code, out = yard.dispatch(*argv('correction', findings=findings))
    if findings:
        assert code == 2 and 'UNAUTHORIZED_TARGET' in out['reasons']
    else:
        assert code == 1 and 'needs the findings' in out['message']
    assert yard.started == []


@needs_opa
def test_T4_a_reviewer_whose_contract_is_not_supported_is_denied(yard, monkeypatch):
    monkeypatch.setattr(adapter.contracted_effects, 'unsupported', lambda contract: 'rules_not_supported')
    yard.authorize()
    code, out = yard.dispatch(*argv())
    assert code == 2 and out['reasons'] == ['CONTRACT_UNSUPPORTED'] and yard.started == []


@needs_opa
def test_T4_a_purpose_of_another_capability_is_refused(yard):
    roles = {**OPERATIONS['roles'], 'architect': {**OPERATIONS['roles']['architect'], 'capability': 'dispatch_other'}}
    yard.with_config(operations={**OPERATIONS, 'roles': roles, 'contracts': ['technical_review']})
    yard.authorize()
    code, out = yard.dispatch(*argv('architectural_review'))
    assert code == 1 and 'not dispatched here' in out['message'] and yard.started == []


# T5: the host fixes what is not of the command line --------------------------------------------------------

@pytest.mark.parametrize('extra', [
    ['--config-dir', 'x'], ['--config-dir=x'], ['--state-dir', 'x'], ['--authorization', 'a.json'], ['--profile', 'q'],
    ['--config', 'x.json'], ['--capability', 'dispatch_developer'], ['--help'], ['--'], ['--', '--live'],
    ['--purp', 'technical_review'], ['--liv'], ['--extra', 'x']])
def test_T5_an_option_the_host_fixes_or_does_not_know_is_refused_before_the_cli(yard, extra):
    yard.journal
    yard.authorize()
    before = journal_state(yard)
    code, out = yard.dispatch(*argv(), *extra)
    assert (code, out['type']) == (1, 'Refused')
    assert yard.started == [] and journal_state(yard) == before


@pytest.mark.parametrize('args', [
    argv(head=None, base=None) + ['--head', H1],                        # one without the other
    argv(head=None) + ['--base', BASE],
    argv(head='abc', base=BASE), argv(head=H1.upper(), base=BASE),
    argv(target=f'other/repo#{PR}'), argv(target=REPO), argv(target='-x/y#1'), argv(target=f'{REPO}#0'),
    argv(findings=['-x'])])
def test_T5_any_other_invocation_is_refused_before_the_cli(yard, args):
    yard.authorize()
    code, out = yard.dispatch(*args)
    assert (code, out['type']) == (1, 'Refused') and yard.started == []


@needs_opa
def test_T5_without_live_it_only_observes(yard):
    yard.authorize()
    code, out = yard.dispatch(*argv(live=False))
    assert (code, out) == (0, {'status': 'observed', 'allowed': True}) and yard.started == []


def test_T5_the_pilot_runtime_dispatches_with_a_purpose_and_never_publishes():
    runtime = pilot_runtime(REPO)
    assert set(runtime.capabilities) == {('orca', 'dispatch_developer'), ('orca', 'dispatch_reviewer'),
                                         ('orca', 'dispatch_architect')}
    assert set(pilot_runtime(REPO, capabilities=['dispatch_reviewer']).capabilities) == {('orca', 'dispatch_reviewer')}
    assert set(pilot_runtime(REPO, capabilities=['dispatch_architect']).capabilities) == {('orca', 'dispatch_architect')}
    assert (publishing.ADAPTER, publishing.CAPABILITY) not in runtime.capabilities
    for wrong in ([], ['publish_review'], ['dispatch_other'], ['dispatch_architect', 'publish_review']):
        with pytest.raises(ValueError):
            pilot_runtime(REPO, capabilities=wrong)
    with pytest.raises(ValueError):
        pilot_runtime('not a repository')
    assert DispatchPilotExtension.namespace == 'worker' and DispatchPilotExtension.domain == runtime.domain
    assert 'worker' not in default_cli.__dict__.get('COMMANDS', ())


# T6: what is composed by default is what it was --------------------------------------------------------------

def test_T6_the_default_composition_and_command_line_are_unchanged(capsys):
    assert list(OrcaRuntime().capabilities.keys()) == [('orca', 'dispatch_developer')]
    with pytest.raises(SystemExit) as exited:
        default_cli.main(['worker', 'dispatch', TARGET, '--profile', 'p'])
    assert exited.value.code == 1 and 'invalid choice' in capsys.readouterr().err
    source = Path(default_cli.__file__).read_text()
    assert not any(name in source for name in ('dispatch_reviewer', 'dispatch_architect', 'publish_review', 'dispatch_pilot',
                                               'review_pilot'))


def test_T6_a_dispatch_without_a_purpose_keeps_its_key_and_expectation(tmp_path):
    cfg = {'repository': REPO, 'issue': 7, 'task_id': 'task_1', 'worktree': 'identity:abc', 'agent': 'opencode',
           'model': 'm', 'expires_at': '2999-01-01T00:00:00+00:00'}
    # The key of ead21e7, computed by hand: the capability, the target and the parameters that are not of the execution.
    assert operation_key(cfg, 'dispatch_developer', {'repository': REPO, 'issue': 7, 'model': 'x', 'task_id': 'y'}) == \
        hashlib.sha256(json.dumps({'capability': 'dispatch_developer', 'target': f'{REPO}#7', 'parameters': {
            'issue': 7, 'repository': REPO}}, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    record = {'origin': None, 'expectation': json.dumps({'execution': {'task': 'task_1', 'worktree': 'identity:abc'}})}
    assert OrcaDomain.SUPPORTED == {'dispatch_developer'} and not is_followed(record)
    assert OrcaRuntime.record({**record, 'resource': 'orca/worktree/x', 'state': 'submitted'})['worktree'] == 'identity:abc'


def test_T6_the_documents_example_is_untouched():
    """A dispatch of software is no part of another domain: its rules are those of v0.5.0, and it names none of this."""
    assert digests()[2] == '52b72b0a436c'
    source = ''.join(p.read_text() for p in (ROOT / 'examples/documents').rglob('*') if p.suffix in ('.py', '.json', '.rego', '.clp'))
    assert not any(name in source for name in ('dispatch_reviewer', 'dispatch_architect', 'dispatch_pilot', 'PurposedDispatch',
                                               'is_followed'))


# T7: the same work, the same key -------------------------------------------------------------------------------

def purposed(profile, name='dispatch_reviewer', **change):
    parameters = {'purpose': 'technical_review', 'task_id': TASK, 'worktree': SELECTOR, 'agent': AGENT, 'model': MODEL,
                  'findings': [], 'head': H1, 'base': BASE, **change}
    return PurposedDispatch(name, profile, {}, parameters, None, runtime=OrcaRuntime(), repository=REPO,
                            worker_limit=1)


def test_T7_who_executes_it_is_no_other_work_and_another_head_is(yard):
    profile = hall_profile(yard)
    key = purposed(profile)._key('pr', TARGET)
    for change in ({'model': 'other/model'}, {'agent': 'pi'}, {'task_id': 'task_0000000000bb'},
                   {'worktree': 'identity:other'}, {'attempt_id': 'at_2'}, {'effort': 'high'}):
        assert purposed(profile, **change)._key('pr', TARGET) == key, change
    assert purposed(profile, head=H2)._key('pr', TARGET) != key
    assert purposed(profile, base=H3)._key('pr', TARGET) != key


@needs_opa
def test_T7_a_native_dispatch_is_not_registered_over(yard):
    dispatch = yard.reviewed()
    out = yard.register(dispatch, 'technical_review', code=1)
    assert 'other values' in out['message'] and 'origin' in out['message']
    assert yard.record(dispatch)['origin'] is None


# T8: what is not told is not recorded as told --------------------------------------------------------------------

@needs_opa
def test_T8_nothing_is_asked_between_the_start_and_its_record(yard, monkeypatch):
    seen = {}
    recorded = Journal.record_receipt

    def record(self, *args, **kwargs):
        seen['asked'] = list(yard.asked[yard.asked.index(next(a for a in yard.asked if a[:2] == ('orchestration', 'worker-start'))) + 1:])
        seen['hub'] = len(yard.hub)
        return recorded(self, *args, **kwargs)
    monkeypatch.setattr(Journal, 'record_receipt', record)
    hub = {}

    def start(*args, **kwargs):
        hub['at'] = len(yard.hub)
        return started(*args, **kwargs)
    started = Orca.worker_start
    monkeypatch.setattr(Orca, 'worker_start', lambda self, **kw: start(self, **kw))
    yard.reviewed()
    assert seen['asked'] == [] and seen['hub'] == hub['at']


@needs_opa
@pytest.mark.parametrize('reshape, run', [
    (lambda r: {k: v for k, v in r.items() if k != 'runId'}, 'run_1'),                          # told once
    (lambda r: {**{k: v for k, v in r.items() if k != 'runId'}, 'dispatch': {}}, None),            # told nowhere
    (lambda r: {**r, 'runId': 'run_2'}, None),                                                     # told twice, otherwise
    (lambda r: {**r, 'runId': 7}, None)])
def test_T8_a_run_not_told_or_contradicted_is_none(yard, reshape, run):
    yard.reshape = reshape
    dispatch = yard.reviewed()
    assert yard.expected(dispatch)['execution']['run'] == run


@needs_opa
def test_T8_what_was_launched_is_not_presumed_from_what_was_asked(yard):
    yard.reshape = lambda r: {**r, 'worker': {}}
    expected = yard.expected(yard.reviewed())
    assert expected['execution']['runtime'] == {'requested': AGENT, 'launched': None}
    assert expected['execution']['model'] == {'requested': MODEL, 'launched': None}
    yard.reshape = lambda r: r


@needs_opa
def test_T8_a_run_that_is_none_proves_nothing(yard):
    yard.reshape = lambda r: {**r, 'runId': 'run_2'}
    dispatch = yard.reviewed()
    assert yard.publish(dispatch, written())[0] == 2 and yard.posted == []
    assert told(yard.ends(dispatch))[0] != 'committed'


@needs_opa
def test_T8_an_expectation_that_cannot_be_bound_keeps_the_receipt_and_is_uncertain(yard, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError('cannot bind')
    monkeypatch.setattr(adapter, 'launched', broken)
    yard.authorize()
    code, out = yard.dispatch(*argv())
    assert code == 1 and len(yard.started) == 1
    record, = [r for r in yard.journal.pending()]
    assert record['state'] == 'uncertain' and record['dispatch_id'] and json.loads(record['receipt'])['dispatchId'] == record['dispatch_id']
    assert 'expectation not bound' in record['detail']


# T9: one rule for what is followed -----------------------------------------------------------------------------

def test_T9_is_followed():
    assert is_followed({'origin': 'external', 'expectation': None})
    assert is_followed({'origin': None, 'expectation': json.dumps({'purpose': 'correction'})})
    for record in ({'origin': None, 'expectation': None}, {'origin': None, 'expectation': ''},
                   {'origin': None, 'expectation': '{not json'}, {'origin': None, 'expectation': json.dumps({'execution': {}})},
                   {'origin': None, 'expectation': json.dumps({'purpose': ''})}, {'origin': 'other', 'expectation': '{"purpose": "x"}'}):
        assert not is_followed(record), record


@needs_opa
def test_T9_a_native_operation_is_described_and_shown_as_followed(yard):
    dispatch = yard.reviewed()
    record = yard.record(dispatch)
    described = yard.next()['operations']
    assert [o['purpose'] for o in described if o['operation_id'] == record['operation_id']] == ['technical_review']
    shown = projected_operation({'id': record['operation_id']}, record, None)
    assert (shown['purpose'], shown['detail']['run']) == ('technical_review', 'run_1')


def test_T9_one_reserved_but_not_started_is_shown_without_its_start(yard):
    preliminary = {'purpose': 'technical_review', 'role': 'reviewer', 'reports': ['technical-review'], 'profiles': ['reviewer'],
                   'effects': ['report_published'], 'findings': [], 'snapshot': {'head': H1, 'base': BASE, 'source': 'observed'},
                   'started_at': None, 'execution': {'run': None, 'task': TASK, 'dispatch': None,
                                                     'runtime': {'requested': AGENT, 'launched': None},
                                                     'model': {'requested': MODEL, 'launched': None}}}
    row = {'origin': None, 'expectation': json.dumps(preliminary), 'observation': None, 'target': TARGET}
    shown = projected_operation({'id': 'op_x'}, row, None)
    assert shown['runtime'] == {'requested': AGENT, 'launched': None, 'observed': None} and shown['detail']['run'] is None


@needs_opa
def test_T9_track_and_publish_refuse_an_operation_without_a_dispatch(yard):
    yard.authorize()
    yard.moved = {'hostId': 'elsewhere', 'identity': None}
    yard.dispatch(*argv())  # reserved, never started
    record = yard.journal.by_key(PurposedKey.of(yard))
    assert record['dispatch_id'] is None and is_followed(record)
    with pytest.raises(ValueError, match='no dispatch_id'):
        OrcaRuntime.followed(hall_profile(yard), record)


@needs_opa
def test_T9_an_ended_native_operation_has_effects_to_check_and_one_without_a_purpose_failed(yard, tmp_path):
    dispatch = yard.reviewed()
    yard.host.finish(dispatch, 'failed', 'exited')
    orca = Orca(runner=yard.orca)
    found, = [o for o in reconcile_operations(yard.journal, orca) if o['dispatch_id'] == dispatch]
    assert found['reconciled'] == 'worker_completed'
    legacy = Journal(tmp_path / 'legacy.db')
    record, _ = legacy.reserve(operation_key='k', capability='dispatch_developer', target=f'{REPO}#7', executor='orca',
                               expectation={'execution': {'task': 'task_1', 'worktree': 'identity:abc'}})
    attempt = legacy.begin_attempt(record['operation_id'])
    legacy.record_receipt(record['operation_id'], attempt, {'dispatchId': dispatch}, dispatch_id=dispatch)
    found, = reconcile_operations(legacy, orca)
    assert found['reconciled'] == 'failed'


@needs_opa
def test_T9_held_counts_a_native_operation(yard):
    dispatch = yard.reviewed()
    record = yard.record(dispatch)
    runtime = OrcaRuntime(**yard.transports(), validator=yard.validate, runtimes={})
    assert runtime._held(hall_profile(yard), [record], ['merge']) != {}
    legacy = {**record, 'expectation': json.dumps({'execution': {'task': TASK, 'worktree': 'identity:abc'}})}
    assert runtime._held(hall_profile(yard), [legacy], ['merge']) == {}
    assert describe(record, [], type('N', (), {'corrections': ()})())['purpose'] == 'technical_review'


# T10: Q03 stays fail-closed ---------------------------------------------------------------------------------------

@needs_opa
@pytest.mark.parametrize('capability', ['dispatch_developer', 'dispatch_reviewer'])
def test_T10_workers_that_cannot_be_verified_count(yard, capability):
    yard.with_config(worker_limit=2)
    yard.extra = [worker(f'ctx_old{i}', 'succeeded', 'unverifiable') for i in range(2)]
    purpose = 'implementation' if capability == 'dispatch_developer' else 'technical_review'
    yard.authorize(capability, asked=material(purpose))
    code, out = yard.dispatch(*argv(purpose))
    assert code == 2 and 'CAPACITY_UNAVAILABLE' in out['reasons'] and yard.started == []


@needs_opa
@pytest.mark.parametrize('capability', ['dispatch_developer', 'dispatch_reviewer'])
def test_T10_an_incomplete_inventory_holds_everything(yard, capability):
    yard.scope = 'run'
    purpose = 'implementation' if capability == 'dispatch_developer' else 'technical_review'
    yard.authorize(capability, asked=material(purpose))
    code, out = yard.dispatch(*argv(purpose))
    assert code == 2 and 'CAPACITY_UNAVAILABLE' in out['reasons'] and yard.started == []


@needs_opa
@pytest.mark.parametrize('capability, purpose', [('dispatch_developer', 'implementation'), ('dispatch_reviewer', 'technical_review'),
                                                 ('dispatch_architect', 'architectural_review')])
def test_105_a_refusal_says_that_orca_listed_one_run_and_only_then(yard, capability, purpose, monkeypatch):
    if capability == 'dispatch_architect':
        architect(yard)
    yard.authorize(capability, asked=material(purpose))
    yard.scope = 'bound'
    for live in (False, True):
        code, out = yard.dispatch(*argv(purpose, live=live))
        assert (code, out) == (2, {'status': 'denied', 'reasons': ['CAPACITY_UNAVAILABLE', 'ORCA_ONE_RUN_ONLY', 'ORCA_UNAVAILABLE']})
    down = lambda exc: lambda args: (_ for _ in ()).throw(exc)  # noqa: E731
    transports = yard.transports()
    monkeypatch.setattr(yard, 'transports', lambda: {**transports, 'orca': Orca(runner=down(OrcaUnreachable('down')))})
    code, out = yard.dispatch(*argv(purpose))
    assert (code, out['status'], out['reasons']) == (2, 'denied', ['CAPACITY_UNAVAILABLE', 'ORCA_UNAVAILABLE'])
    assert [n['text'] for n in out['notes']] == ['not verified whether the model exists: Orca did not identify the worktree']
    monkeypatch.setattr(yard, 'transports', lambda: {**transports, 'github': GitHub(runner=down(GitHubError('down')))})
    code, out = yard.dispatch(*argv(purpose))
    assert code == 2 and 'ORCA_UNAVAILABLE' in out['reasons']  # it was not even asked
    assert 'ORCA_ONE_RUN_ONLY' not in out['reasons']
    assert yard.started == []


@pytest.mark.parametrize('capability', ['dispatch_developer', 'dispatch_reviewer'])
def test_T10_an_incomplete_inventory_holds_the_recheck_and_the_execution(yard, capability, monkeypatch):
    purpose = 'implementation' if capability == 'dispatch_developer' else 'technical_review'
    yard.authorize(capability, asked=material(purpose))
    runtime = OrcaRuntime(**yard.transports(), validator=yard.validate, runtimes={})
    parameters = {'purpose': purpose, 'task_id': TASK, 'worktree': SELECTOR, 'agent': AGENT, 'model': MODEL,
                  'findings': [], 'head': H1, 'base': BASE}
    domain = PurposedDispatch(capability, hall_profile(yard), json.loads(yard.grant.read_text()), parameters, yard.journal,
                              runtime=runtime, repository=REPO, worker_limit=8)
    monkeypatch.setattr(Orca, 'inventory', lambda self: Inventory([], 1, 'Orca listed the workers of one Run, not all'))
    action = Action(capability, TARGET, parameters)
    assert any('capacity not proven' in p for p in domain._recheck(action, 'pr', PR, Orca(runner=yard.orca).worktree_info(SELECTOR)))
    with pytest.raises(JournalError, match='inventory incomplete'):
        domain.execute(action)
    assert yard.started == []


# T11: the policy, alone, is tested in guard_test.rego; here it is the one the command line asks -----------------

@needs_opa
def test_T11_the_policy_of_the_fixture_decides_with_the_facts_of_each_dispatch(yard):
    yard.authorize()
    code, out = yard.dispatch(*argv(live=False))
    assert code == 0
    yard.authorize(**{ATTESTATIONS[0]: False})
    code, out = yard.dispatch(*argv(live=False))
    assert (code, out) == (2, {'status': 'denied', 'reasons': ['LAUNCH_BUDGET_UNVERIFIED']})


# Corrections of the review of #51 ----------------------------------------------------------------------------

@needs_opa
@pytest.mark.parametrize('purpose, capability', [('technical_review', 'dispatch_reviewer'),
                                                 ('implementation', 'dispatch_developer')])
def test_a_pr_without_its_revisions_is_denied_cleanly(yard, purpose, capability):
    yard.journal
    yard.authorize(capability, asked=material(purpose))
    before = journal_state(yard)
    for live in (False, True):
        code, out = yard.dispatch(*argv(purpose, head=None, live=live))
        assert (code, out['status']) == (2, 'denied'), out
        assert {'UNAUTHORIZED_TARGET', 'DUPLICATE_OR_UNCERTAIN', 'DUPLICATE_OPERATION'} <= set(out['reasons'])
    assert yard.started == [] and journal_state(yard) == before


@pytest.mark.parametrize('bound', [['not', 'a', 'mapping'], {'value': object()}, {'value': {1, 2}}])
def test_an_expectation_that_cannot_be_recorded_keeps_the_receipt_and_is_uncertain(tmp_path, bound):
    journal = Journal(tmp_path / 'j.db')
    receipt = {'dispatchId': 'ctx_1', 'runId': 'run_1'}
    with pytest.raises(TypeError):
        coordination.submit(journal, key='k', capability='dispatch_reviewer', target=TARGET, parameters={},
                            recheck=lambda: [], start=lambda _: receipt, identify=lambda r: r['dispatchId'],
                            bind_expectation=lambda r, d: bound, executor='orca', expectation={'purpose': 'technical_review'})
    record = journal.by_dispatch('ctx_1', 'orca')
    assert record['state'] == 'uncertain' and record['dispatch_id'] == 'ctx_1'
    assert json.loads(record['receipt']) == receipt and json.loads(record['expectation']) == {'purpose': 'technical_review'}
    assert 'expectation not bound' in record['detail']


# #55: an architect, for the architectural review and the reassessment of a PR (DA1 to DA5) --------------------------

ARCHITECT = {'architectural_review': ('dev.architectural-review', 'architectural-review'),
             'reassessment': ('dev.reassessment', 'architectural-reassessment')}
REVIEWS = ['technical_review', 'architectural_review', 'reassessment']


def architect(yard, contracts=REVIEWS):
    """A project that asks for the contract of each review, and whose workers are served as architects."""
    yard.with_config(operations={**OPERATIONS, 'contracts': list(contracts)})
    yard.serves = 'architect'
    return yard


def architect_key(purpose, head=H1, base=BASE):
    return coordination.operation_key('dispatch_architect', TARGET, {'purpose': purpose, 'head': head, 'base': base,
                                                                     'findings': []})


def dispatched(yard, purpose):
    yard.authorize('dispatch_architect', asked=material(purpose))
    code, out = yard.dispatch(*argv(purpose))
    assert code == 0 and out['status'] == 'submitted', out
    return out['receipt']['dispatchId']


@pytest.fixture
def office(tmp_path, capsys):
    return architect(Yard(tmp_path, capsys))


# T1, T2 of #55: each purpose binds its own contract with the receipt, without a new schema

@needs_opa
@pytest.mark.parametrize('purpose', ARCHITECT)
def test_55_T1_T2_an_architect_binds_the_contract_of_its_purpose_with_its_receipt(office, purpose):
    dispatch = dispatched(office, purpose)
    record, expected = office.record(dispatch), office.expected(dispatch)
    assert (record['state'], record['capability'], record['resource'], record['dispatch_id']) == (
        'submitted', 'dispatch_architect', None, dispatch)
    assert record['operation_key'] == architect_key(purpose) and is_followed(record)
    assert (expected['purpose'], expected['writes'], expected['role'], expected['reports']) == (
        purpose, False, 'architect', [ARCHITECT[purpose][1]])
    assert expected['snapshot'] == {'head': H1, 'base': BASE, 'source': 'observed'} and expected['authority']['bound_to'] == 'pr'
    contract = expected['contract']
    assert (contract['id'], contract['version']) == (ARCHITECT[purpose][0], 1) and not reviews.unsupported(contract)
    binding = contract['binding']
    assert binding['execution'] == f'orca:{dispatch}' and binding['operation'] == record['operation_key']
    assert (binding['pr'], binding['snapshot']) == (PR, {'head': H1, 'base': BASE})
    with sqlite3.connect(office.path / 'state/journal.db') as db:
        assert db.execute('pragma user_version').fetchone()[0] == 1
    assert [e['kind'] for e in office.journal.events(record['operation_id'])] == ['intended', 'attempt', 'submitted']
    assert len(office.started) == 1


@needs_opa
@pytest.mark.parametrize('purpose', ARCHITECT)
def test_55_T1_T2_looking_writes_nothing(office, purpose):
    office.journal
    office.authorize('dispatch_architect', asked=material(purpose))
    before = journal_state(office)
    assert office.dispatch(*argv(purpose, live=False)) == (0, {'status': 'observed', 'allowed': True})
    assert journal_state(office) == before and office.started == []


@needs_opa
def test_55_T1_the_worktree_is_verified_again_right_before_the_start(office):
    office.authorize('dispatch_architect', asked=material('architectural_review'))
    office.moved = {'hostId': 'elsewhere', 'identity': None}
    code, out = office.dispatch(*argv('architectural_review'))
    assert code == 1 and 'no longer the worktree' in out['message'] and office.started == []
    assert office.journal.by_key(architect_key('architectural_review'))['state'] == 'not_committed'


@needs_opa
def test_55_T1_two_architects_hold_no_worktree_and_do_not_exclude_each_other(office):
    first = dispatched(office, 'architectural_review')
    second = dispatched(office, 'reassessment')
    assert first != second and office.record(first)['resource'] is None and office.record(second)['resource'] is None


# T3 of #55: dispatched, published, proven, for each contract

@needs_opa
@pytest.mark.parametrize('purpose', ARCHITECT)
def test_55_T3_dispatched_by_the_pilot_published_by_the_other_and_tracked_until_proven(office, purpose):
    assert digests() == (CLP, '392c6d67dfd4', '52b72b0a436c')
    dispatch = dispatched(office, purpose)
    code, out = office.publish(dispatch, written(ARCHITECT[purpose][1]))
    assert code == 0 and out['receipt']['outcome'] == 'answered' and len(office.posted) == 1, out
    assert told(office.ends(dispatch)) == COMMITTED
    assert len(office.started) == 1 and digests() == (CLP, '392c6d67dfd4', '52b72b0a436c')


@needs_opa
def test_55_T3_the_report_of_another_purpose_proves_nothing(office):
    dispatch = dispatched(office, 'reassessment')
    office.publish(dispatch, written('architectural-review'))
    assert told(office.ends(dispatch))[0] != 'committed'


# T4 of #55: what is not this dispatch is refused

@needs_opa
@pytest.mark.parametrize('purpose', ARCHITECT)
def test_55_T4_an_architect_is_not_dispatched_on_an_issue(office, purpose):
    office.authorize('dispatch_architect', ISSUE_TARGET, material(purpose, kind='issue', number=ISSUE))
    code, out = office.dispatch(*argv(purpose, ISSUE_TARGET, head=None))
    assert code == 2 and {'UNAUTHORIZED_TARGET', 'PR_NOT_OPEN', 'CONTRACT_UNSUPPORTED'} <= set(out['reasons'])
    assert office.started == []


@needs_opa
@pytest.mark.parametrize('purpose', ARCHITECT)
def test_55_T4_a_pr_without_its_revisions_is_denied_cleanly(office, purpose):
    office.journal
    office.authorize('dispatch_architect', asked=material(purpose))
    before = journal_state(office)
    for live in (False, True):
        code, out = office.dispatch(*argv(purpose, head=None, live=live))
        assert (code, out['status']) == (2, 'denied'), out
        assert {'UNAUTHORIZED_TARGET', 'DUPLICATE_OR_UNCERTAIN', 'DUPLICATE_OPERATION'} <= set(out['reasons'])
    assert office.started == [] and journal_state(office) == before


@needs_opa
@pytest.mark.parametrize('purpose', ARCHITECT)
def test_55_T4_an_architect_names_no_finding(office, purpose):
    key = known_finding(office)
    office.authorize('dispatch_architect', asked=material(purpose))
    code, out = office.dispatch(*argv(purpose, findings=[key]))
    assert code == 1 and 'needs the findings' in out['message'] and office.started == []


@needs_opa
@pytest.mark.parametrize('change', [{'model': 'other/model'}, {'purpose': 'reassessment'}, {'head': H2}])
def test_55_T4_a_digest_of_other_parameters_is_denied(office, change):
    office.authorize('dispatch_architect', asked={**material('architectural_review'), **change})
    code, out = office.dispatch(*argv('architectural_review'))
    assert code == 2 and 'UNAUTHORIZED_TARGET' in out['reasons'] and office.started == []


@needs_opa
@pytest.mark.parametrize('capability', ['dispatch_reviewer', 'dispatch_developer', 'publish_review'])
def test_55_T4_an_authorization_of_another_capability_is_denied(office, capability):
    office.authorize(capability, asked=material('architectural_review'))
    code, out = office.dispatch(*argv('architectural_review'))
    assert code == 2 and 'UNAUTHORIZED_TARGET' in out['reasons'] and office.started == []


@needs_opa
@pytest.mark.parametrize('moved', ['head', 'base'])
def test_55_T4_revisions_that_moved_are_not_the_ones_authorized(office, moved):
    office.authorize('dispatch_architect', asked=material('reassessment'))
    setattr(office.pull, moved, H3)
    code, out = office.dispatch(*argv('reassessment'))
    assert code == 2 and 'SNAPSHOT_NOT_CURRENT' in out['reasons'] and office.started == []


@needs_opa
def test_55_T4_revisions_that_move_after_the_policy_are_seen_before_the_start(office, monkeypatch):
    office.authorize('dispatch_architect', asked=material('architectural_review'))
    checked = PurposedDispatch._recheck

    def moving(self, *args):
        office.pull.head = H2
        return checked(self, *args)
    monkeypatch.setattr(PurposedDispatch, '_recheck', moving)
    code, out = office.dispatch(*argv('architectural_review'))
    assert code == 1 and 'no longer at the revisions' in out['message'] and office.started == []


@needs_opa
@pytest.mark.parametrize('purpose', ARCHITECT)
def test_55_T4_a_project_that_does_not_ask_for_its_contract_is_denied(office, purpose):
    architect(office, contracts=['technical_review'])
    office.authorize('dispatch_architect', asked=material(purpose))
    code, out = office.dispatch(*argv(purpose))
    assert code == 2 and out['reasons'] == ['CONTRACT_UNSUPPORTED'] and office.started == []


@needs_opa
@pytest.mark.parametrize('how', ['no architect role', 'no purpose', 'a role that writes', 'another capability'])
def test_55_T4_a_profile_without_an_architect_for_the_purpose_is_refused(office, how):
    roles, purposes = dict(OPERATIONS['roles']), dict(OPERATIONS['purposes'])
    if how == 'no architect role':
        del roles['architect']
    elif how == 'no purpose':
        del purposes['architectural_review']
    elif how == 'a role that writes':
        roles['architect'] = {**roles['architect'], 'writes': True}
    else:
        purposes['architectural_review'] = {**purposes['architectural_review'], 'role': 'reviewer'}
    office.with_config(operations={**OPERATIONS, 'roles': roles, 'purposes': purposes, 'contracts': REVIEWS})
    office.authorize('dispatch_architect', asked=material('architectural_review'))
    code, out = office.dispatch(*argv('architectural_review'))
    assert code == 1 and out['status'] == 'error' and office.started == [], out


@pytest.mark.parametrize('attestation', ATTESTATIONS)
def test_55_T4_a_profile_that_attests_is_refused(office, attestation):
    office.with_config(**{attestation: True})
    office.authorize('dispatch_architect', asked=material('reassessment'))
    code, out = office.dispatch(*argv('reassessment'))
    assert code == 1 and 'belong to the authorization file' in out['message'] and office.started == []


@needs_opa
@pytest.mark.parametrize('change, reason', [
    ({ATTESTATIONS[0]: DROP}, 'LAUNCH_BUDGET_UNVERIFIED'), ({ATTESTATIONS[1]: False}, 'MODEL_OR_ACCOUNT_UNVERIFIED'),
    ({ATTESTATIONS[2]: 'yes'}, 'DEPENDENCIES_OR_WORKTREE_UNVERIFIED'), ({'expires_at': '2000-01-01T00:00:00Z'}, 'UNAUTHORIZED_TARGET'),
    ({'approved': False}, 'UNAUTHORIZED_TARGET'), ({'authority_id': DROP}, 'UNAUTHORIZED_TARGET')])
def test_55_T4_an_authorization_that_does_not_attest_is_denied(office, change, reason):
    office.authorize('dispatch_architect', asked=material('architectural_review'), **change)
    code, out = office.dispatch(*argv('architectural_review'))
    assert code == 2 and reason in out['reasons'] and office.started == []


@needs_opa
def test_55_T4_a_second_dispatch_of_the_same_work_is_refused(office):
    dispatched(office, 'architectural_review')
    code, out = office.dispatch(*argv('architectural_review'))
    assert code == 2 and {'DUPLICATE_OR_UNCERTAIN', 'DUPLICATE_OPERATION'} <= set(out['reasons'])
    assert len(office.started) == 1


@needs_opa
def test_55_T4_workers_that_cannot_be_verified_count(office):
    office.with_config(worker_limit=2)
    office.extra = [worker(f'ctx_old{i}', 'succeeded', 'unverifiable') for i in range(2)]
    office.authorize('dispatch_architect', asked=material('architectural_review'))
    code, out = office.dispatch(*argv('architectural_review'))
    assert code == 2 and 'CAPACITY_UNAVAILABLE' in out['reasons'] and office.started == []


@needs_opa
@pytest.mark.parametrize('purpose', ARCHITECT)
def test_55_T4_an_architect_purpose_is_not_dispatched_as_a_reviewer(office, purpose):
    office.authorize('dispatch_reviewer', asked=material(purpose))
    runtime = pilot_runtime(REPO, capabilities=['dispatch_reviewer'], **office.transports(), validator=office.validate,
                            runtimes={})
    code, out = office.dispatch(*argv(purpose), runtime=runtime)
    assert code != 0 and office.started == [], out
    with pytest.raises(ValueError, match='dispatch_reviewer is not dispatched for purpose'):
        PurposedDispatch('dispatch_reviewer', hall_profile(office), {}, {
            'purpose': purpose, 'task_id': TASK, 'worktree': SELECTOR, 'agent': AGENT, 'model': MODEL, 'head': H1,
            'base': BASE}, None, runtime=OrcaRuntime(), repository=REPO, worker_limit=1)
    with pytest.raises(ValueError, match='is not dispatched for purpose'):
        PurposedDispatch('dispatch_architect', hall_profile(office), {}, {
            'purpose': 'technical_review', 'task_id': TASK, 'worktree': SELECTOR, 'agent': AGENT, 'model': MODEL,
            'head': H1, 'base': BASE}, None, runtime=OrcaRuntime(), repository=REPO, worker_limit=1)


# T5 of #55: the default composition, the command line and the other domain do not know it

def test_55_T5_the_default_composition_does_not_dispatch_an_architect():
    assert list(OrcaRuntime().capabilities.keys()) == [('orca', 'dispatch_developer')]
    assert OrcaDomain.SUPPORTED == {'dispatch_developer'}
    assert 'dispatch_architect' not in Path(default_cli.__file__).read_text()
    source = ''.join(p.read_text() for p in (ROOT / 'examples/documents').rglob('*') if p.suffix in ('.py', '.json', '.rego', '.clp'))
    assert 'dispatch_architect' not in source and digests()[2] == '52b72b0a436c'


def test_55_T5_the_architect_is_decided_on_the_facts_of_a_reviewer():
    assert adapter.PURPOSES['dispatch_architect'] == {'architectural_review', 'reassessment'}
    assert adapter.FACTS['dispatch_architect'] == adapter.FACTS['dispatch_reviewer']
    # 11 facts of #55, and since V08-R1 of #68 the 12th, authorized_scoped, which a developer never has.
    # Since #105 inventory_of_all_runs too, and since #107 permissions_applied, for the three of them. Since #116, terminal_of_run and
    # model_listed as well.
    assert len(adapter.FACTS['dispatch_architect']) == 16 and 'issue_open' not in adapter.FACTS['dispatch_architect']
    assert 'authorized_scoped' in adapter.FACTS['dispatch_architect']
    assert len(adapter.FACTS['dispatch_developer']) == 13 and 'authorized_scoped' not in adapter.FACTS['dispatch_developer']


# T6 of #55: the same work, the same key; another purpose or another HEAD is other work

def test_55_T6_who_executes_it_is_no_other_work_and_another_purpose_or_head_is(office):
    profile = hall_profile(office)
    for purpose in ARCHITECT:
        key = purposed(profile, 'dispatch_architect', purpose=purpose)._key('pr', TARGET)
        assert key == architect_key(purpose)
        for change in ({'model': 'other/model'}, {'agent': 'pi'}, {'task_id': 'task_0000000000bb'},
                       {'worktree': 'identity:other'}, {'attempt_id': 'at_2'}, {'effort': 'high'}):
            assert purposed(profile, 'dispatch_architect', purpose=purpose, **change)._key('pr', TARGET) == key, change
        assert purposed(profile, 'dispatch_architect', purpose=purpose, head=H2)._key('pr', TARGET) != key
        assert purposed(profile, 'dispatch_architect', purpose=purpose, base=H3)._key('pr', TARGET) != key
    assert architect_key('architectural_review') != architect_key('reassessment')
    assert architect_key('architectural_review') != PurposedKey.of(office)


@needs_opa
def test_55_T6_the_same_purpose_at_a_new_head_is_new_work(office):
    first = dispatched(office, 'architectural_review')
    office.pull.head = H2
    office.authorize('dispatch_architect', asked=material('architectural_review', head=H2))
    code, out = office.dispatch(*argv('architectural_review', head=H2))
    assert code == 0, out
    second = out['receipt']['dispatchId']
    assert office.record(first)['operation_key'] != office.record(second)['operation_key']
    assert office.record(second)['operation_key'] == architect_key('architectural_review', head=H2)


# Q9 of #60: what holds no slot does not hold the pilot, and what may hold one still does -----------------------

CAPACITIES = {'dispatch_developer': 'implementation', 'dispatch_reviewer': 'technical_review',
              'dispatch_architect': 'architectural_review'}
FREE = [*(transferred(f'ctx_t{i}') for i in range(3)), not_materialized('ctx_n')]


@needs_opa
@pytest.mark.parametrize('capability', CAPACITIES)
def test_Q9_dispatches_that_hold_nothing_do_not_take_the_slots(yard, capability):
    purpose = CAPACITIES[capability]
    if capability == 'dispatch_architect':
        architect(yard)
    yard.with_config(worker_limit=2)
    yard.extra = [*FREE, retained('ctx_r')]  # four that hold nothing, over the limit, and one that may
    yard.authorize(capability, asked=material(purpose))
    assert yard.dispatch(*argv(purpose, live=False)) == (0, {'status': 'observed', 'allowed': True})
    code, out = yard.dispatch(*argv(purpose))
    assert code == 0 and out['status'] == 'submitted' and len(yard.started) == 1, out


@needs_opa
@pytest.mark.parametrize('capability', CAPACITIES)
def test_Q9_the_ones_that_may_hold_a_slot_still_fill_them(yard, capability):
    purpose = CAPACITIES[capability]
    if capability == 'dispatch_architect':
        architect(yard)
    yard.with_config(worker_limit=2)
    yard.extra = [*FREE, retained('ctx_r'), worker('ctx_u', 'succeeded', 'unverifiable')]
    yard.authorize(capability, asked=material(purpose))
    code, out = yard.dispatch(*argv(purpose))
    assert code == 2 and 'CAPACITY_UNAVAILABLE' in out['reasons'] and yard.started == []


# P072-R1 through the pilots: a reviewer that ended well while its publication was authorized ---

@needs_opa
def test_V1_a_reviewer_that_exited_and_succeeded_is_published_once_and_tracked_until_proven(yard):
    assert digests() == (CLP, '392c6d67dfd4', '52b72b0a436c')
    dispatch = yard.reviewed()
    yard.host.finish(dispatch, 'succeeded', 'exited')  # its resource released while the human authorized
    code, out = yard.publish(dispatch, written())
    assert code == 0 and out['receipt']['outcome'] == 'answered' and len(yard.posted) == 1, out
    assert told(yard.ends(dispatch)) == COMMITTED and len(yard.posted) == 1
    assert yard.publish(dispatch, written()) == (2, {'status': 'denied', 'reasons': ['ALREADY_CALLED', 'OPERATION_NOT_OPEN']})
    assert len(yard.posted) == 1


@needs_opa
@pytest.mark.parametrize('state, liveness', [('failed', 'exited'), ('cancelled', 'exited'), ('ready', 'exited'),
                                             ('succeeded', 'unverifiable')])
def test_V3_a_reviewer_that_did_not_end_well_is_not_published(yard, state, liveness):
    dispatch = yard.reviewed()
    yard.host.finish(dispatch, state, liveness)
    code, out = yard.publish(dispatch, written())
    assert (code, out) == (2, {'status': 'denied', 'reasons': ['EXECUTION_NOT_PUBLISHABLE']}) and yard.posted == []
    assert yard.journal.calls(yard.record(dispatch)['operation_id']) == []


@needs_opa
def test_V5_one_that_ended_well_but_is_of_another_execution_is_not_published(yard):
    dispatch = yard.reviewed()
    yard.host.finish(dispatch, 'succeeded', 'exited')
    yard.host.workers[dispatch]['dispatch']['runId'] = 'run_other'
    code, out = yard.publish(dispatch, written())
    assert (code, out) == (2, {'status': 'denied', 'reasons': ['EXECUTION_UNVERIFIED']}) and yard.posted == []


# P072-R4: what was launched, where worker-start --full says it -------------------------------

EFFECTIVE = {'agent': 'claude', 'model': 'claude-sonnet-5', 'effort': 'high'}


@pytest.mark.parametrize('receipt, told', [
    ({'runId': 'run_1', 'launch': {'requested': {'agent': 'codex', 'model': 'm'}, 'effective': EFFECTIVE}},
     ('run_1', 'claude', 'claude-sonnet-5', None)),                                                   # at the root, as Orca says it
    ({'runId': 'run_1', 'startOptions': {'launch': {'effective': EFFECTIVE}}}, ('run_1', 'claude', 'claude-sonnet-5', None)),
    ({'runId': 'run_1', 'worker': {'startOptions': {'launch': {'effective': EFFECTIVE}}}}, ('run_1', 'claude', 'claude-sonnet-5', None)),
    ({'runId': 'run_1', 'launch': {'requested': EFFECTIVE}}, ('run_1', None, None, None)),                # asked is not launched
    ({'runId': 'run_1', 'launch': {'requested': EFFECTIVE, 'effective': {}}}, ('run_1', None, None, None)),
    ({'runId': 'run_1', 'startOptions': {'launch': {'effective': EFFECTIVE}}, 'launch': {'effective': EFFECTIVE}},
     ('run_1', 'claude', 'claude-sonnet-5', None)),                                                   # both, and they agree
    ({'runId': 'run_1', 'startOptions': {'launch': {'effective': EFFECTIVE}}, 'launch': {'effective': {**EFFECTIVE, 'model': 'other'}}},
     ('run_1', 'claude', None, None)),                                                                # the model they disagree on
    ({'runId': 'run_1', 'worker': {'startOptions': {'launch': {'effective': EFFECTIVE}}}, 'launch': {'effective': {**EFFECTIVE, 'agent': 'codex'}}},
     ('run_1', None, 'claude-sonnet-5', None)),                                                       # the agent
    ({'runId': 'run_1', 'startOptions': {'launch': {'effective': {'agent': 'claude'}}}, 'launch': {'effective': {'model': 'm'}}},
     ('run_1', 'claude', 'm', None)),                                                                 # each told once
    ({'runId': 'run_1', 'launch': {'effective': {'agent': 7, 'model': ''}}}, ('run_1', None, None, None))])
def test_V8_what_was_launched_is_what_orca_says_it_launched(receipt, told):
    assert adapter.launched(receipt) == told


@needs_opa
def test_V8_a_start_that_says_it_at_the_root_is_recorded_as_launched(yard):
    yard.reshape = lambda r: {**r, 'worker': {}, 'launch': {'requested': {'agent': 'codex', 'model': 'm'}, 'effective': EFFECTIVE}}
    expected = yard.expected(yard.reviewed())
    assert expected['execution']['runtime'] == {'requested': AGENT, 'launched': 'claude'}
    assert expected['execution']['model'] == {'requested': MODEL, 'launched': 'claude-sonnet-5'}
