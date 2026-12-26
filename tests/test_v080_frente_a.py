"""v0.8.0, Frente A (#68, phase 2): V08-R1 to V08-R4, cases T1 to T12 of the issue.

V08-R1: one authorization scoped to a PR at its revisions (``check_scoped_binding``), for a reviewer, an architect and
publishing, never for a developer nor for giving an operation up. V08-R2: a dispatch that explicitly supersedes one that
failed, was not committed or was abandoned (``--supersedes``). V08-R3: the body of a PR into an integration branch says
which issue it closes (``closes_issue_body``). V08-R4: the sessions of Claude Code, read only (``ClaudeCode``).

Orca, GitHub and the runtimes are simulated: no worker is launched and nothing reaches GitHub. The policy cases of
V08-R1 are also in guard_test.rego.
"""
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from acp_fixtures import BASE, H1, H2, PR, REPO
from sawe.authorization import AuthorizationError, check_binding, check_scoped_binding, parameters_digest
from sawe.engine import Action
from sawe.journal import JournalError
from sawe.opa import OPA
from sawe_dev import units
from sawe_dev.units import closing_issues_from_body
from sawe_orca import adapter, dispatch_pilot, publishing
from sawe_orca.adapter import ATTESTATIONS, PurposedDispatch
from sawe_orca.claude import ClaudeCode, slug
from sawe_orca.github import GitHub
from sawe_orca.opencode import OpenCode
from sawe_orca.orca import Orca
from sawe_orca.pi import Pi
from sawe_orca.runtime import OrcaRuntime, _integration_branches
from sawe_orca.transcript import RuntimeEvidenceError
from test_acquisition import hall_profile
from test_dispatch_contracts_and_pilot import (AGENT, CLP, DROP, ISSUE_TARGET, SELECTOR, TASK, Yard, architect, argv,
                                               digests, material, purposed)
from test_documents import needs_opa
from test_managed import ISSUE, MODEL, OPERATIONS, TARGET, Desk, status
from test_review_receipt import COMMITTED, told, written

ROOT = Path(__file__).parents[1]
SCOPE = {'repository': REPO, 'pr': PR, 'head': H1, 'base': BASE}


def scoped_grant(capabilities=('dispatch_reviewer',), scope=SCOPE, **change):
    """One grant for the PR at its revisions, with the agents and models it may be dispatched with."""
    grant = {'approved': True, 'authority_id': 'human-1', 'expires_at': '2999-01-01T00:00:00Z', 'profile': 'p',
             'target': TARGET, 'capabilities': list(capabilities), 'grant_mode': 'scoped',
             'scope_digest': parameters_digest(scope), 'allowed_agents': [AGENT], 'allowed_models': [MODEL],
             **dict.fromkeys(ATTESTATIONS, True)}
    grant.update(change)
    return {k: v for k, v in grant.items() if v is not DROP}


class Scoped(Yard):
    def grants(self, grant):
        self.grant.write_text(json.dumps(grant))

    def publish_with(self, dispatch, body, grant):
        """The review of that operation through the R21 host, with the grant given."""
        original = self.authorization
        self.authorization = lambda *_: grant  # noqa: E731 - what Yard.publish writes as the grant
        try:
            return self.publish(dispatch, body)
        finally:
            self.authorization = original


@pytest.fixture
def yard(tmp_path, capsys):
    return Scoped(tmp_path, capsys)


@pytest.fixture
def office(tmp_path, capsys):
    return architect(Scoped(tmp_path, capsys))


def submitted(yard, *args):
    code, out = yard.dispatch(*args)
    assert code == 0 and out['status'] == 'submitted', out
    return out['receipt']['dispatchId']


def denied(yard, *args, reason='UNAUTHORIZED_TARGET'):
    code, out = yard.dispatch(*args)
    assert code == 2 and out['status'] == 'denied' and reason in out['reasons'], out
    return out


# T1: the kernel's scoped binding, and an exact one that never takes it ----------------------------------------------

def test_T1_a_scoped_grant_binds_exactly_its_scope_target_profile_and_capability():
    grant = scoped_grant()
    check_scoped_binding(grant, profile='p', target=TARGET, capability='dispatch_reviewer', scope=SCOPE)
    for change, kwargs in [
            ({'grant_mode': DROP}, {}), ({'grant_mode': 'exact'}, {}), ({'profile': 'q'}, {}),
            ({'target': f'{REPO}#*'}, {}), ({'target': f'{REPO}#{PR}*'}, {}), ({'target': '*'}, {}),
            ({'target': TARGET.upper()}, {}), ({'target': 7}, {}), ({'capabilities': 'dispatch_reviewer'}, {}),
            ({'capabilities': ['dispatch_architect']}, {}), ({'parameters_digest': parameters_digest(SCOPE)}, {}),
            ({'scope_digest': DROP}, {}), ({'scope_digest': parameters_digest({**SCOPE, 'head': H2})}, {}),
            ({'pr': PR}, {'operational': ('pr',)}), ({'head': H1}, {'operational': ('repository', 'head')})]:
        with pytest.raises(AuthorizationError):
            check_scoped_binding(scoped_grant(**change), profile='p', target=TARGET, capability='dispatch_reviewer',
                                 scope=SCOPE, **kwargs)
    with pytest.raises(AuthorizationError):  # another scope, the same grant
        check_scoped_binding(grant, profile='p', target=TARGET, capability='dispatch_reviewer', scope={**SCOPE, 'pr': 2})


def test_T1_an_exact_grant_and_a_scoped_one_never_mix():
    asked = {'repository': REPO, 'pr': PR}
    exact = {'profile': 'p', 'target': TARGET, 'capabilities': ['c'], 'parameters_digest': parameters_digest(asked)}
    for mode in (DROP, 'exact'):
        check_binding({k: v for k, v in {**exact, 'grant_mode': mode}.items() if v is not DROP},
                      profile='p', target=TARGET, capability='c', material=asked)
    with pytest.raises(AuthorizationError, match='scope_digest'):
        check_binding({**exact, 'scope_digest': parameters_digest(asked)}, profile='p', target=TARGET, capability='c',
                      material=asked)
    for mode in ('scoped', 'other', ''):
        with pytest.raises(AuthorizationError, match='not an exact authorization'):
            check_binding({**exact, 'grant_mode': mode}, profile='p', target=TARGET, capability='c', material=asked)
    # A scoped grant is never taken for an exact one, nor the opposite, whatever digest it carries.
    with pytest.raises(AuthorizationError):
        check_binding(scoped_grant(capabilities=['c'], parameters_digest=parameters_digest(asked)), profile='p',
                      target=TARGET, capability='c', material=asked)


def test_T1_the_kernel_knows_nothing_of_github_nor_of_prs():
    source = (ROOT / 'src/sawe/authorization.py').read_text().casefold()
    assert 'github' not in source and 'pull' not in source and '"pr"' not in source and 'head' not in source


# T2: one scoped grant dispatches a reviewer and an architect ------------------------------------------------------

@needs_opa
def test_T2_a_scoped_grant_dispatches_a_reviewer_and_says_so_in_its_expectation(yard):
    yard.grants(scoped_grant())
    dispatch = submitted(yard, *argv())
    authority = yard.expected(dispatch)['authority']
    assert authority == {'status': 'covered', 'id': 'human-1', 'expires_at': '2999-01-01T00:00:00Z', 'bound_to': 'pr',
                         'grant_mode': 'scoped'}
    assert len(yard.started) == 1


@needs_opa
@pytest.mark.parametrize('purpose', ['architectural_review', 'reassessment'])
def test_T2_a_scoped_grant_dispatches_an_architect(office, purpose):
    office.grants(scoped_grant(['dispatch_architect']))
    dispatch = submitted(office, *argv(purpose))
    expected = office.expected(dispatch)
    assert expected['authority']['grant_mode'] == 'scoped' and expected['purpose'] == purpose
    assert office.record(dispatch)['capability'] == 'dispatch_architect'


@needs_opa
def test_T2_an_exact_grant_records_no_grant_mode(yard):
    yard.authorize()
    assert 'grant_mode' not in yard.expected(submitted(yard, *argv()))['authority']


@needs_opa
@pytest.mark.parametrize('change, reason', [
    ({'allowed_agents': DROP}, 'UNAUTHORIZED_TARGET'), ({'allowed_agents': []}, 'UNAUTHORIZED_TARGET'),
    ({'allowed_agents': ['pi']}, 'UNAUTHORIZED_TARGET'), ({'allowed_agents': AGENT}, 'UNAUTHORIZED_TARGET'),
    ({'allowed_agents': [AGENT, '']}, 'UNAUTHORIZED_TARGET'),
    ({'allowed_models': DROP}, 'UNAUTHORIZED_TARGET'), ({'allowed_models': ['other/model']}, 'UNAUTHORIZED_TARGET'),
    ({'scope_digest': parameters_digest({**SCOPE, 'head': H2})}, 'UNAUTHORIZED_TARGET'),
    ({'target': f'{REPO}#*'}, 'UNAUTHORIZED_TARGET'), ({'capabilities': ['dispatch_architect']}, 'UNAUTHORIZED_TARGET'),
    ({'parameters_digest': parameters_digest(material())}, 'UNAUTHORIZED_TARGET'),
    ({'expires_at': '2000-01-01T00:00:00Z'}, 'UNAUTHORIZED_TARGET'), ({'approved': False}, 'UNAUTHORIZED_TARGET'),
    ({'authority_id': DROP}, 'UNAUTHORIZED_TARGET'), ({'profile': 'q'}, 'UNAUTHORIZED_TARGET'),
    *(({field: 'x'}, 'UNAUTHORIZED_TARGET') for field in adapter.PURPOSED_OPERATIONAL),
    ({ATTESTATIONS[0]: DROP}, 'LAUNCH_BUDGET_UNVERIFIED'), ({ATTESTATIONS[1]: False}, 'MODEL_OR_ACCOUNT_UNVERIFIED'),
    ({ATTESTATIONS[2]: 'yes'}, 'DEPENDENCIES_OR_WORKTREE_UNVERIFIED')])
def test_T2_a_scoped_grant_that_is_not_for_this_dispatch_is_denied(yard, change, reason):
    yard.grants(scoped_grant(**change))
    denied(yard, *argv(), reason=reason)
    assert yard.started == []


@needs_opa
def test_T2_a_scoped_grant_is_of_the_revisions_it_names(yard):
    yard.grants(scoped_grant())
    denied(yard, *argv(head=H2), reason='UNAUTHORIZED_TARGET')  # another HEAD is not the scope, nor the PR
    assert yard.started == []


# T3: never a developer, never giving up ---------------------------------------------------------------------------

@needs_opa
@pytest.mark.parametrize('target, kind', [(TARGET, 'pr'), (ISSUE_TARGET, 'issue')])
def test_T3_a_developer_is_never_dispatched_on_a_scoped_grant(yard, target, kind):
    scope = SCOPE if kind == 'pr' else {'repository': REPO, 'issue': ISSUE}
    yard.grants(scoped_grant(['dispatch_developer'], scope=scope, target=target))
    out = denied(yard, *argv('implementation', target, head=H1 if kind == 'pr' else None))
    assert out['reasons'] == ['UNAUTHORIZED_TARGET'] and yard.started == []


def test_T3_the_developer_has_no_scoped_fact_and_its_check_is_exact_only(yard):
    profile = hall_profile(yard)
    developer = purposed(profile, 'dispatch_developer', purpose='implementation')
    developer.authorization = scoped_grant(['dispatch_developer'])
    assert developer._authorized_scoped('pr', PR, TARGET)[0] is False
    assert developer._authorized('pr', PR, TARGET)[0] is False
    assert 'authorized_scoped' not in adapter.FACTS['dispatch_developer']


def test_T3_an_operation_is_never_given_up_on_a_scoped_grant(tmp_path, capsys):
    desk = Desk(tmp_path, capsys)
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.host.finish(dispatch)
    for grant in ({'grant_mode': 'scoped', 'scope_digest': parameters_digest(SCOPE)},
                  {'grant_mode': 'scoped', 'scope_digest': parameters_digest(SCOPE), 'parameters_digest': DROP}):
        execution = desk.run('operation', 'show', dispatch)['expectation']['execution']
        desk.authorize(execution, bound=('pr', PR), capabilities=['abandon_operation'])
        path = desk.path / 'a.json'
        written_grant = {**json.loads(path.read_text()), **grant}
        path.write_text(json.dumps({k: v for k, v in written_grant.items() if v is not DROP}))
        out = desk.run('--authorization', str(path), 'operation', 'close', dispatch, '--profile', 'p',
                       '--reason', 'superseded', code=1)
        assert 'abandoning needs an authorization' in out['message'], out
    assert desk.run('operation', 'show', dispatch)['state'] == 'worker_completed'


# T4: one scoped grant for a reviewer and an architect, dispatched and published -----------------------------------

ALL = ('dispatch_reviewer', 'dispatch_architect', 'publish_review')


@needs_opa
def test_T4_one_scoped_grant_dispatches_and_publishes_the_reviewer_and_the_architect(office):
    grant = scoped_grant(ALL)
    office.grants(grant)
    office.serves = 'reviewer'
    reviewer = submitted(office, *argv('technical_review'))
    office.serves = 'architect'
    architect_ = submitted(office, *argv('architectural_review'))
    for dispatch, kind in ((reviewer, 'technical-review'), (architect_, 'architectural-review')):
        code, out = office.publish_with(dispatch, written(kind), grant)
        assert code == 0 and out['receipt']['outcome'] == 'answered', out
    assert len(office.posted) == 2
    assert told(office.ends(reviewer)) == COMMITTED
    assert told(office.ends(architect_)) == COMMITTED
    assert digests() == (CLP, '392c6d67dfd4', '52b72b0a436c')


@needs_opa
def test_T4_a_scoped_grant_of_another_snapshot_or_without_publishing_publishes_nothing(yard):
    yard.grants(scoped_grant())
    dispatch = submitted(yard, *argv())
    for grant in (scoped_grant(['publish_review'], scope={**SCOPE, 'head': H2}), scoped_grant(['dispatch_reviewer']),
                  scoped_grant(['publish_review'], target=f'{REPO}#*'),
                  scoped_grant(['publish_review'], operation='x'), scoped_grant(['publish_review'], version='x')):
        code, out = yard.publish_with(dispatch, written(), grant)
        assert code == 2 and out['status'] == 'denied' and 'UNAUTHORIZED_PUBLICATION' in out['reasons'], out
    assert yard.posted == []


class _Reached(Exception):
    pass


class _Journal:
    def begin_call(self, *args, **kwargs):
        raise _Reached


GUARDS = ('operation_open', 'contract_supported', 'execution_verified', 'execution_publishable', 'snapshot_current',
          'report_admissible', 'publisher_in_scope')


def _executed(facts):
    """``Publishing._execute`` with these facts: what it refuses, or that it would reserve the call."""
    examined = Publishing = publishing.Publishing.__new__(publishing.Publishing)
    binding = {'execution': 'orca:d', 'repository': REPO, 'pr': PR, 'snapshot': {'head': H1, 'base': BASE}}
    Publishing.journal, Publishing.publisher = _Journal(), None
    Publishing.authorization = {'approved': True, 'expires_at': '2999-01-01T00:00:00Z'}
    Publishing._asked = lambda action: ({'operation_id': 'op_1'}, {'contract': {'binding': binding}}, {'id': 'e'}, 'b')
    Publishing._examined = lambda action: (facts, {}, [])
    Publishing._call = lambda *args: None
    try:
        examined._execute(Action('publish_review', TARGET, {}))
    except _Reached:
        return None
    except JournalError as exc:
        return str(exc)
    raise AssertionError('neither refused nor reserved')


FACTS = {'authorized': True, 'authorized_scoped': False, **dict.fromkeys(GUARDS, True), 'execution_running': True,
         'already_called': False}


def test_T4_publishing_is_authorized_by_either_grant_and_lacks_nothing_else():
    assert _executed(FACTS) is None
    assert _executed({**FACTS, 'authorized': False, 'authorized_scoped': True}) is None
    assert _executed({**FACTS, 'authorized': False, 'authorized_scoped': True, 'execution_running': False}) is None
    assert _executed({**FACTS, 'authorized': False}) == 'not published: authorized'
    for guard in GUARDS:
        for authorized in ({'authorized': True}, {'authorized': False, 'authorized_scoped': True}):
            assert _executed({**FACTS, **authorized, guard: False}) == f'not published: {guard}', guard


def test_T4_the_publisher_never_takes_more_than_a_comment():
    asked = []
    publisher = publishing.ReviewPublisher(lambda path, payload: asked.append(payload) or {'id': 1})
    publisher.publish(REPO, PR, H1, 'body')
    assert asked == [{'commit_id': H1, 'event': 'COMMENT', 'body': 'body'}]


# T5: a policy that knows only ``authorized`` keeps deciding as it did ----------------------------------------------

LEGACY = '''package legacy
import rego.v1
reasons contains "UNAUTHORIZED" if { not input.facts.authorized == true }
default allow := false
allow if { count(reasons) == 0 }
decision := {"allow": allow, "reasons": sort([r | some r in reasons])}
'''


@needs_opa
def test_T5_a_legacy_policy_decides_on_authorized_alone(tmp_path):
    policy = tmp_path / 'legacy.rego'
    policy.write_text(LEGACY)
    opa = OPA(policy, 'data.legacy.decision')
    action = Action('publish_review', TARGET, {})
    assert opa.evaluate(action, {'authorized': True, 'authorized_scoped': False}).allowed
    assert opa.evaluate(action, {'authorized': True}).allowed
    assert not opa.evaluate(action, {'authorized': False, 'authorized_scoped': True}).allowed


@needs_opa
def test_T5_the_pilot_policy_still_allows_an_exact_grant_without_the_scoped_fact(tmp_path):
    opa = OPA(ROOT / 'tests/fixtures/domains/orca-pilot/policies/guard.rego', 'data.sawe.pilot.decision')
    reviewer = dict.fromkeys(adapter.FACTS['dispatch_reviewer'], True)
    del reviewer['authorized_scoped']
    assert opa.evaluate(Action('dispatch_reviewer', TARGET, {}), reviewer).allowed
    assert not opa.evaluate(Action('dispatch_reviewer', TARGET, {}), {**reviewer, 'authorized': False}).allowed
    assert opa.evaluate(Action('dispatch_reviewer', TARGET, {}),
                        {**reviewer, 'authorized': False, 'authorized_scoped': True}).allowed
    developer = dict.fromkeys(adapter.FACTS['dispatch_developer'], True)
    assert not opa.evaluate(Action('dispatch_developer', TARGET, {}),
                            {**developer, 'authorized': False, 'authorized_scoped': True}).allowed


# T6: a dispatch that explicitly supersedes one that failed, was not committed or was abandoned ------------------------

def _settle(journal, operation, state):
    path = {'failed': ['failed'], 'not_committed': ['uncertain', 'not_committed'],
            'abandoned': ['worker_completed', 'abandoned'], 'worker_completed': ['worker_completed'],
            'uncertain': ['uncertain'], 'committed': ['worker_completed', 'committed'], 'submitted': []}[state]
    for step in path:
        journal.mark(operation, step, detail='fixture')


def _rows(yard):
    with sqlite3.connect(yard.path / 'state/journal.db') as db:
        db.row_factory = sqlite3.Row
        return {r['operation_id']: dict(r) for r in db.execute('select * from operations')}, db.execute(
            'pragma user_version').fetchone()[0]


@needs_opa
@pytest.mark.parametrize('state', ['failed', 'not_committed', 'abandoned'])
def test_T6_a_dispatch_supersedes_one_that_did_not_succeed_with_a_new_key(yard, state):
    yard.authorize()
    first = yard.record(submitted(yard, *argv()))
    _settle(yard.journal, first['operation_id'], state)
    denied(yard, *argv(), reason='DUPLICATE_OR_UNCERTAIN')  # finding 3b: without saying so, it is the same work
    before, version = _rows(yard)
    asked = material(supersedes=first['operation_id'])
    yard.authorize(asked=asked)
    second = yard.record(submitted(yard, *argv(**{'--supersedes': first['operation_id']})))
    after, version_after = _rows(yard)
    assert second['operation_key'] != first['operation_key'] and second['state'] == 'submitted'
    assert yard.expected(second['dispatch_id'])['supersedes'] == first['operation_id']
    assert after[first['operation_id']] == before[first['operation_id']]  # nothing of what was is rewritten
    assert (version, version_after) == (1, 1) and len(yard.started) == 2


@needs_opa
def test_T6_a_scoped_grant_covers_the_superseding_dispatch(yard):
    yard.grants(scoped_grant())
    first = yard.record(submitted(yard, *argv()))
    _settle(yard.journal, first['operation_id'], 'failed')
    second = yard.record(submitted(yard, *argv(**{'--supersedes': first['operation_id']})))
    expected = yard.expected(second['dispatch_id'])
    assert (expected['supersedes'], expected['authority']['grant_mode']) == (first['operation_id'], 'scoped')


@needs_opa
def test_T6_an_implementation_from_an_issue_is_superseded_the_same_way(yard):
    yard.serves = 'developer'
    yard.authorize('dispatch_developer', ISSUE_TARGET, material('implementation', kind='issue', number=ISSUE))
    first = yard.record(submitted(yard, *argv('implementation', ISSUE_TARGET, head=None)))
    _settle(yard.journal, first['operation_id'], 'failed')
    yard.authorize('dispatch_developer', ISSUE_TARGET, material('implementation', kind='issue', number=ISSUE,
                                                                 supersedes=first['operation_id']))
    second = yard.record(submitted(yard, *argv('implementation', ISSUE_TARGET, head=None,
                                               **{'--supersedes': first['operation_id']})))
    assert yard.expected(second['dispatch_id'])['supersedes'] == first['operation_id']


@needs_opa
def test_T6_an_exact_grant_that_does_not_name_what_it_supersedes_is_not_for_it(yard):
    yard.authorize()
    first = yard.record(submitted(yard, *argv()))
    _settle(yard.journal, first['operation_id'], 'failed')
    denied(yard, *argv(**{'--supersedes': first['operation_id']}), reason='UNAUTHORIZED_TARGET')


# T7: anything else is refused -----------------------------------------------------------------------------------------

@needs_opa
@pytest.mark.parametrize('state', ['submitted', 'worker_completed', 'uncertain', 'committed'])
def test_T7_one_that_may_still_act_or_already_did_is_not_superseded(yard, state):
    yard.grants(scoped_grant())
    first = yard.record(submitted(yard, *argv()))
    _settle(yard.journal, first['operation_id'], state)
    out = denied(yard, *argv(**{'--supersedes': first['operation_id']}), reason='DUPLICATE_OR_UNCERTAIN')
    assert 'DUPLICATE_OPERATION' in out['reasons'] and len(yard.started) == 1


@needs_opa
def test_T7_an_unknown_operation_or_another_work_is_not_superseded(office):
    office.grants(scoped_grant(['dispatch_reviewer', 'dispatch_architect']))
    first = office.record(submitted(office, *argv('architectural_review')))
    _settle(office.journal, first['operation_id'], 'failed')
    denied(office, *argv('architectural_review', **{'--supersedes': 'op_unknown'}), reason='DUPLICATE_OR_UNCERTAIN')
    denied(office, *argv('reassessment', **{'--supersedes': first['operation_id']}), reason='DUPLICATE_OR_UNCERTAIN')
    denied(office, *argv('technical_review', **{'--supersedes': first['operation_id']}), reason='DUPLICATE_OR_UNCERTAIN')
    assert len(office.started) == 1


@needs_opa
def test_T7_another_attempt_of_the_chain_that_may_still_act_blocks_it(yard):
    yard.grants(scoped_grant())
    first = yard.record(submitted(yard, *argv()))
    _settle(yard.journal, first['operation_id'], 'failed')
    second = yard.record(submitted(yard, *argv(**{'--supersedes': first['operation_id']})))
    assert second['state'] == 'submitted'
    # The first is superseded again while the second may still act: refused, under any key.
    denied(yard, *argv(**{'--supersedes': first['operation_id']}), reason='DUPLICATE_OR_UNCERTAIN')
    _settle(yard.journal, second['operation_id'], 'failed')
    third = yard.record(submitted(yard, *argv(**{'--supersedes': second['operation_id']})))
    assert yard.expected(third['dispatch_id'])['supersedes'] == second['operation_id'] and len(yard.started) == 3


class _Rows:
    """A journal that has these operations: what ``_supersedes_state`` reads, and nothing else."""

    def __init__(self, *rows):
        self.rows = {r['operation_id']: r for r in rows}

    def get(self, operation_id):
        return self.rows.get(operation_id)

    def pending(self):
        return [r for r in self.rows.values() if r['state'] in ('intended', 'submitted', 'worker_completed', 'uncertain')]

    def settled(self, targets):
        return [r for r in self.rows.values() if r['target'] in set(targets) and r['state'] not in (
            'intended', 'submitted', 'worker_completed', 'uncertain')]


def _row(operation, state, *, capability='dispatch_reviewer', target=TARGET, profile='p', purpose='technical_review',
         pr=PR, issue=None, head=H1, base=BASE, findings=()):
    return {'operation_id': operation, 'state': state, 'capability': capability, 'target': target, 'profile': profile,
            'expectation': json.dumps({'purpose': purpose, 'pr': pr, 'issue': issue, 'findings': list(findings),
                                       'snapshot': {'head': head, 'base': base}})}


@pytest.mark.parametrize('state', ['intended', 'submitted', 'worker_completed', 'uncertain', 'committed'])
def test_T7_the_state_of_the_superseded_one_is_checked(yard, state):
    dispatch = purposed(hall_profile(yard), supersedes='op_prev')
    dispatch.journal = _Rows(_row('op_prev', state))
    assert dispatch._supersedes_state('pr', PR, TARGET)[0] is False
    dispatch.journal = _Rows(_row('op_prev', 'failed'))
    assert dispatch._supersedes_state('pr', PR, TARGET) == (True, None)


@pytest.mark.parametrize('change', [{'capability': 'dispatch_architect'}, {'target': f'{REPO}#9'}, {'profile': 'q'},
                                    {'purpose': 'architectural_review'}, {'pr': 9}, {'head': H2}, {'base': H2},
                                    {'findings': ['RV-01']}])
def test_T7_only_the_same_work_is_superseded(yard, change):
    dispatch = purposed(hall_profile(yard), supersedes='op_prev')
    dispatch.journal = _Rows(_row('op_prev', 'failed', **change))
    assert dispatch._supersedes_state('pr', PR, TARGET)[0] is False


@pytest.mark.parametrize('other', ['intended', 'submitted', 'worker_completed', 'uncertain', 'committed'])
def test_T7_no_other_attempt_of_the_same_work_may_still_act_or_have_acted(yard, other):
    dispatch = purposed(hall_profile(yard), supersedes='op_prev')
    dispatch.journal = _Rows(_row('op_prev', 'abandoned'), _row('op_other', other), _row('op_unrelated', 'submitted', head=H2))
    assert dispatch._supersedes_state('pr', PR, TARGET)[0] is False
    dispatch.journal = _Rows(_row('op_prev', 'abandoned'), _row('op_other', 'failed'), _row('op_unrelated', 'submitted', head=H2))
    assert dispatch._supersedes_state('pr', PR, TARGET)[0] is True


@pytest.mark.parametrize('value', ['', 'op_', 'op_a b', 'opx', '-op_1', 7, 'op_1;rm'])
def test_T7_supersedes_is_an_operation_id(yard, value):
    with pytest.raises(ValueError, match='invalid supersedes'):
        purposed(hall_profile(yard), supersedes=value)


@pytest.mark.parametrize('value', ['op_', '-op_1', 'x', 'op_1/2'])
def test_T7_the_host_refuses_what_is_not_an_operation_id_before_the_cli(yard, value):
    yard.authorize()
    code, out = yard.dispatch(*argv(**{'--supersedes': value}))
    assert code == 1 and out['type'] == 'Refused' and yard.started == []


@needs_opa
def test_T7_the_state_is_read_again_right_before_the_start(yard, monkeypatch):
    yard.grants(scoped_grant())
    first = yard.record(submitted(yard, *argv()))
    _settle(yard.journal, first['operation_id'], 'failed')
    real = PurposedDispatch._supersedes_state
    seen = []

    def once(self, *args):  # valid when the policy decides; another attempt appears before the start
        seen.append(args)
        return real(self, *args) if len(seen) == 1 else (False, 'another attempt meanwhile')

    monkeypatch.setattr(PurposedDispatch, '_supersedes_state', once)
    code, out = yard.dispatch(*argv(**{'--supersedes': first['operation_id']}))
    assert code != 0 and out['status'] != 'submitted' and len(yard.started) == 1, out


# T8: what the body of a PR says it closes --------------------------------------------------------------------------

@pytest.mark.parametrize('body, expected', [
    ('Closes #12', [12]), ('closes: #12', [12]), ('CLOSE #1\nclosed #2\nfix #3\nfixes #4\nfixed #5', [1, 2, 3, 4, 5]),
    ('resolve #6, resolves #7 and Resolved #8', [6, 7, 8]), ('Fixes:   #9', [9]),
    (f'Closes {REPO}#10', [10]), (f'closes {REPO.upper()}#11', [11]), ('closes other/repo#12', []),
    ('```\ncloses #13\n```\nfixes #14', [14]), ('~~~\ncloses #15\n~~~', []),
    ('````\ncloses #16\n```\ncloses #17\n````\nfixes #18', [18]), ('~~~\n```\ncloses #19\n~~~\nfix #20', [20]),
    ('use `closes #21` and ``fixes #22`` here; fix #23', [23]), ('xcloses #24 closes#25 closes #0 closes #26a', []),
    ('closes #27 and closes #27', [27]), ('', []), (None, []), (42, []), ('mentions #28 only', [])])
def test_T8_the_issues_a_body_closes(body, expected):
    assert closing_issues_from_body(body, REPO) == expected


# T9: an integration branch the profile names ------------------------------------------------------------------------

def _associated(tmp_path, capsys, *, body, closing=(), base='develop', **config):
    desk = Desk(tmp_path, capsys, **config)
    desk.pull.body, desk.pull.closing = body, list(closing)
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch, target=f'{REPO}#{ISSUE}')
    if base != 'develop':
        original = desk.pull.gh
        desk.pull.gh = lambda args: json.dumps({**json.loads(original(args)), 'baseRefName': base}) if (
            'closingIssuesReferences' in ','.join(map(str, args))) else original(args)
    return desk, desk.run('operation', 'associate', dispatch, '--profile', 'p', '--pr', str(PR))


def test_T9_without_integration_branches_the_body_is_only_declared(tmp_path, capsys):
    assert _associated(tmp_path, capsys, body=f'Closes #{ISSUE}')[1]['pr_basis'] == 'declared'


def test_T9_into_an_integration_branch_the_body_closes_the_issue(tmp_path, capsys):
    desk, found = _associated(tmp_path, capsys, body=f'Closes #{ISSUE}', integration_branches=['develop'])
    assert found['pr_basis'] == 'closes_issue_body'
    event = [e for e in desk.run('operation', 'show', desk.host.workers and next(iter(desk.host.workers)))['events']
             if e['kind'] == 'associated'][-1]
    detail = json.loads(event['detail'])
    assert (detail['basis'], detail['verified']) == ('closes_issue_body', True)
    assert units.VERIFIED['closes_issue_body'] is True
    assert units.ASSOCIATIONS.index('declared') < units.ASSOCIATIONS.index('closes_issue_body') < units.ASSOCIATIONS.index('closes_issue')


def test_T9_github_closing_still_comes_first(tmp_path, capsys):
    assert _associated(tmp_path, capsys, body=f'Closes #{ISSUE}', closing=[ISSUE],
                       integration_branches=['develop'])[1]['pr_basis'] == 'closes_issue'


@pytest.mark.parametrize('body, config', [(f'```\nCloses #{ISSUE}\n```', ['develop']), (f'Closes #{ISSUE + 1}', ['develop']),
                                          (f'Closes other/repo#{ISSUE}', ['develop']), (f'Closes #{ISSUE}', ['main'])])
def test_T9_what_is_not_this_issue_into_an_integration_branch_is_declared(tmp_path, capsys, body, config):
    assert _associated(tmp_path, capsys, body=body, integration_branches=config)[1]['pr_basis'] == 'declared'


def test_T9_next_tells_the_association_by_its_own_name(tmp_path, capsys):
    desk = Desk(tmp_path, capsys, issue=ISSUE, integration_branches=['develop'])
    desk.pull.body = f'Fixes #{ISSUE}'
    assert desk.next()['issue_association'] == 'closes_issue_body'
    desk.pull.closing = [ISSUE]
    assert desk.next()['issue_association'] == 'verified'


def test_T9_next_without_the_key_is_unchanged(tmp_path, capsys):
    desk = Desk(tmp_path, capsys, issue=ISSUE)
    desk.pull.body = f'Fixes #{ISSUE}'
    assert desk.next()['issue_association'] == 'unverified'


@pytest.mark.parametrize('value', ['develop', [''], [1], {'develop': True}, ['develop', None]])
def test_T9_integration_branches_is_a_list_of_branch_names(value):
    with pytest.raises(ValueError, match='integration_branches'):
        _integration_branches({'integration_branches': value})
    assert _integration_branches({}) == frozenset() and _integration_branches({'integration_branches': None}) == frozenset()
    assert _integration_branches({'integration_branches': ['develop', 'release']}) == {'develop', 'release'}


# T10: a Claude Code session confirms what its worker did ------------------------------------------------------------

def _iso(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat().replace('+00:00', 'Z')


def claude_lines(dispatch, session, *, cwd=None, session_id=None):
    """The session as Claude Code writes it: the brief, what the agent wrote and ran, and what each command answered."""
    cwd, session_id = cwd or session['directory'], session_id or f'sess-{dispatch}'
    head = {'cwd': cwd, 'sessionId': session_id, 'isSidechain': False}
    lines = [{'type': 'summary', 'summary': 'not a message'}]
    for item in session['pi']:
        at = _iso(item['timestamp'] if item['timestamp'] > 10 ** 9 else datetime.now(timezone.utc).timestamp() * 1000)
        if item['role'] == 'user':
            lines.append({**head, 'type': 'user', 'timestamp': at, 'message': {'role': 'user', 'content': strings_of(item)}})
        elif item['role'] == 'assistant':
            parts = [({'type': 'text', 'text': p['text']} if p['type'] == 'text' else
                      {'type': 'tool_use', 'id': p['id'], 'name': 'Bash', 'input': {'command': p['arguments']['command']}})
                     for p in item['content']]
            lines.append({**head, 'type': 'assistant', 'timestamp': at,
                          'message': {'role': 'assistant', 'model': session['model'], 'content': parts}})
        else:
            lines.append({**head, 'type': 'user', 'timestamp': at, 'message': {'role': 'user', 'content': [
                {'type': 'tool_result', 'tool_use_id': item['toolCallId'], 'content': item['content'][0]['text'],
                 **({'is_error': item['isError']} if 'isError' in item else {})}]}})
    # A side conversation that names the dispatch is not the worker's own.
    lines.append({**head, 'type': 'user', 'isSidechain': True, 'timestamp': _iso(1), 'message': {'content': 'ctx_other'}})
    return lines


def strings_of(item):
    return '\n'.join(p['text'] for p in item['content'] if p.get('type') == 'text')


class ClaudeDesk(Desk):
    """A desk whose workers may run in Claude Code, whose sessions it keeps where Claude Code does."""

    def __init__(self, path, capsys, **config):
        super().__init__(path, capsys, **config)
        self.claude = path / 'claude'

    def save_claude(self):
        for dispatch, session in self.host.sessions.items():
            if session['runtime'] == 'claude':
                folder = self.claude / slug(session['directory'])
                folder.mkdir(parents=True, exist_ok=True)
                body = ''.join(json.dumps(x) + '\n' for x in claude_lines(dispatch, session))
                (folder / f'{dispatch}.jsonl').write_text(body + '{"type": "assist', encoding='utf-8')

    def run(self, *args, code=0):
        self.host.save_pi()
        self.save_claude()
        from sawe.cli import main
        runtime = OrcaRuntime(**self.transports(), validator=lambda report: True, runtimes={
            'opencode': OpenCode(runner=self.host.opencode), 'pi': Pi(self.host.pi), 'claude': ClaudeCode(self.claude)})
        got = main(['--config-dir', str(self.path), '--state-dir', str(self.path / 'state'), *args],
                   **self.composition(runtime))
        out = json.loads(self.capsys.readouterr().out)
        assert got == code, out
        return out


CLAUDE_MODEL = 'claude-sonnet-5'


def test_T10_a_claude_session_confirms_the_delivery_and_track_commits(tmp_path, capsys):
    desk = ClaudeDesk(tmp_path, capsys)
    dispatch = desk.host.dispatch(1, None, runtime='claude', model=CLAUDE_MODEL, asked=CLAUDE_MODEL)
    desk.register(dispatch, target=f'{REPO}#{ISSUE}')
    assert status(desk.track(dispatch))[:2] == ('submitted', 'running')
    desk.host.say(dispatch, command='git commit -m "feat: x"', answer=f'[topic {H2[:7]}] feat: x\n 1 file changed\n')
    desk.open_pull(dispatch)                       # gh pr create
    desk.deliver(dispatch)                         # git push, and gh pr comment with the report
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    seen = result['observation']
    assert status(result)[:4] == ('committed', 'ended', 'confirmed', 'proven'), seen
    assert seen['pr'] == PR and seen['association'] == 'created_by_operation'
    assert seen['session']['models'] == [CLAUDE_MODEL] and seen['session']['profiles'] == []
    assert seen['session']['id'] == f'sess-{dispatch}'
    assert list(seen['delivery']['evidence'].values()) == [
        {'succeeded': True, 'published': True, 'exclusive': True, 'unedited': True}]


def test_T10_each_command_is_one_step_with_its_answer_and_how_it_ended(tmp_path):
    root, directory = tmp_path, '/w/pr-1'
    folder = root / slug(directory)
    folder.mkdir(parents=True)
    head = {'cwd': directory, 'sessionId': 's-1'}
    entries = [
        {**head, 'type': 'user', 'timestamp': '2026-12-19T10:00:00Z', 'message': {'content': 'Dispatch ctx_1. Go.'}},
        {**head, 'type': 'assistant', 'timestamp': '2026-12-19T10:00:01Z', 'message': {'model': 'm', 'content': [
            {'type': 'text', 'text': 'pushing'}, {'type': 'tool_use', 'id': 't1', 'name': 'Bash',
                                                  'input': {'command': 'git push origin HEAD:topic'}},
            {'type': 'tool_use', 'id': 't2', 'name': 'Read', 'input': {'file_path': '/x'}}]}},
        {**head, 'type': 'user', 'timestamp': '2026-12-19T10:00:03Z', 'message': {'content': [
            {'type': 'tool_result', 'tool_use_id': 't1', 'content': 'pushed', 'is_error': False},
            {'type': 'tool_result', 'tool_use_id': 't2', 'content': 'file'},
            {'type': 'tool_result', 'tool_use_id': 'unknown', 'content': 'x'}]}},
        {**head, 'type': 'assistant', 'message': {'model': 'm2', 'content': [{'type': 'text', 'text': 'no date'}]}}]
    (folder / 'a.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in entries))
    session = ClaudeCode(root).session(directory, 'ctx_1', 0)
    begin = datetime(2026, 12, 19, 10, 0, 1, tzinfo=timezone.utc).timestamp()
    assert session.id == 's-1' and set(session.models) == {'m', 'm2'}
    assert [(s.began, s.written, s.ended, s.answer, s.ok) for s in session.steps] == [
        (begin, 'pushing', None, '', None), (begin, 'git push origin HEAD:topic', None, '', None),
        (begin, 'git push origin HEAD:topic', begin + 2, 'pushed', True)]


def test_T10_the_default_runtime_reads_claude_code():
    runtime = OrcaRuntime()
    assert isinstance(runtime.runtimes['claude'], ClaudeCode)
    assert runtime.runtimes['claude'].root == Path.home() / '.claude/projects'
    assert list(runtime.capabilities) == [('orca', 'dispatch_developer')]


# T11: what is not the worker's own session in its directory is none -------------------------------------------------

def _write(root, directory, name, entries, tail='', mtime=None):
    folder = root / slug(directory)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{name}.jsonl'
    path.write_text(''.join(json.dumps(e) + '\n' for e in entries) + tail, encoding='utf-8')
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def _brief(directory='/w/pr-1', dispatch='ctx_1', **change):
    return {'type': 'user', 'cwd': directory, 'sessionId': 's', 'timestamp': '2026-12-19T10:00:00Z',
            'message': {'content': f'Dispatch {dispatch}.'}, **change}


def _said(directory='/w/pr-1', **change):
    return {'type': 'assistant', 'cwd': directory, 'timestamp': '2026-12-19T10:00:01Z',
            'message': {'model': 'm', 'content': [{'type': 'text', 'text': 'hello'}]}, **change}


def test_T11_a_side_conversation_is_not_the_workers(tmp_path):
    _write(tmp_path, '/w/pr-1', 'a', [_brief(isSidechain=True), _said(isSidechain=True)])
    assert ClaudeCode(tmp_path).session('/w/pr-1', 'ctx_1', 0) is None


def test_T11_a_truncated_last_line_is_left_out_and_a_broken_one_is_unreadable(tmp_path):
    _write(tmp_path, '/w/pr-1', 'a', [_brief(), _said()], tail='{"type": "assist')
    assert ClaudeCode(tmp_path).session('/w/pr-1', 'ctx_1', 0) is not None
    folder = tmp_path / slug('/w/pr-1')
    (folder / 'a.jsonl').write_text(json.dumps(_brief()) + '\n{"broken\n' + json.dumps(_said()) + '\n')
    with pytest.raises(RuntimeEvidenceError, match='unreadable Claude session: JSONDecodeError'):
        ClaudeCode(tmp_path).session('/w/pr-1', 'ctx_1', 0)


def test_T11_what_a_tool_answered_is_never_a_brief(tmp_path):
    answer = {'type': 'user', 'cwd': '/w/pr-1', 'timestamp': '2026-12-19T10:00:00Z', 'message': {'content': [
        {'type': 'tool_result', 'tool_use_id': 't', 'content': 'Dispatch ctx_1.'}]}}
    _write(tmp_path, '/w/pr-1', 'a', [_brief(dispatch='ctx_other'), answer, _said()])
    assert ClaudeCode(tmp_path).session('/w/pr-1', 'ctx_1', 0) is None


@pytest.mark.parametrize('cwds', [('/w/pr_1', '/w/pr_1'), ('/w/pr-1', '/w/pr_1'), (None, None)])
def test_T11_a_directory_with_the_same_slug_is_another(tmp_path, cwds):
    assert slug('/w/pr_1') == slug('/w/pr-1')
    _write(tmp_path, '/w/pr-1', 'a', [_brief(directory=cwds[0]), _said(directory=cwds[1])])
    assert ClaudeCode(tmp_path).session('/w/pr-1', 'ctx_1', 0) is None


def test_T11_a_trailing_slash_is_the_same_directory(tmp_path):
    _write(tmp_path, '/w/pr-1', 'a', [_brief(directory='/w/pr-1'), _said(directory='/w/pr-1')])
    assert ClaudeCode(tmp_path).session('/w/pr-1/', 'ctx_1', 0) is not None


def test_T11_none_or_two_sessions_are_no_session(tmp_path):
    reader = ClaudeCode(tmp_path)
    assert reader.session('/w/pr-1', 'ctx_1', 0) is None                      # no folder
    _write(tmp_path, '/w/pr-1', 'a', [_brief(dispatch='ctx_2'), _said()])
    assert reader.session('/w/pr-1', 'ctx_1', 0) is None                      # none names it
    _write(tmp_path, '/w/pr-1', 'b', [_brief(), _said()])
    assert reader.session('/w/pr-1', 'ctx_1', 0) is not None
    _write(tmp_path, '/w/pr-1', 'c', [_brief(), _said()])
    assert reader.session('/w/pr-1', 'ctx_1', 0) is None                      # two do: none is


def test_T11_a_session_older_than_the_dispatch_is_not_its(tmp_path):
    _write(tmp_path, '/w/pr-1', 'a', [_brief(), _said()], mtime=1_000)
    assert ClaudeCode(tmp_path).session('/w/pr-1', 'ctx_1', 2_000) is None
    assert ClaudeCode(tmp_path).session('/w/pr-1', 'ctx_1', 500) is not None


def test_T11_claude_code_tells_no_permissions(tmp_path):
    assert ClaudeCode(tmp_path).permissions('/w/pr-1', 'developer', [{'action': 'shell', 'resource': 'git push'}]) is None


# T12: the boundaries ---------------------------------------------------------------------------------------------------

def test_T12_nothing_of_v080_reaches_the_journal_schema_the_rules_or_the_examples():
    assert digests() == (CLP, '392c6d67dfd4', '52b72b0a436c')
    example = ''.join(p.read_text() for p in (ROOT / 'examples').rglob('*') if p.suffix in ('.py', '.json', '.rego'))
    for word in ('scope_digest', 'supersedes', 'closes_issue_body', 'integration_branches', 'ClaudeCode'):
        assert word not in example
    journal = (ROOT / 'src/sawe/journal.py').read_text()
    assert 'supersedes' not in journal and 'scope_digest' not in journal


def test_T12_the_claude_reader_and_the_kernel_stay_in_their_layers():
    claude = (ROOT / 'src/sawe_orca/claude.py').read_text()
    assert 'subprocess' not in claude and 'open(' not in claude.replace('read_text', '')
    kernel = ''.join(p.read_text() for p in (ROOT / 'src/sawe').rglob('*.py'))
    assert 'claude' not in kernel.casefold() and 'closes_issue_body' not in kernel


def test_T12_the_pilot_host_still_dispatches_with_a_purpose_only():
    runtime = dispatch_pilot.pilot_runtime(REPO)
    assert set(runtime.capabilities) == {('orca', name) for name in dispatch_pilot.CAPABILITIES}
    assert (publishing.ADAPTER, publishing.CAPABILITY) not in runtime.capabilities
