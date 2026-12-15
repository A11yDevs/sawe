"""Acceptance of the PR cycle through ``OrcaRuntime.next()``.

Nothing here hands a conclusion to the engine: every fact is derived from the
published artifacts.
"""
import pytest

from sawe.work_unit import ResourceRef
from acp_fixtures import (BASE, H2, H3, PASSED, PENDING, PR, REPO, Observer, PullRequest, considers, envelope,
                          finding, installed_validator, proposal, responds_to, supersedes)
from sawe_orca.github import GitHub
from sawe_orca.runtime import OrcaRuntime


def opened(*findings):
    """H1 with implementation, technical review and the Architect's consolidation."""
    pull = PullRequest()
    pull.report('implementation-report')
    review = pull.report('technical-review', findings)
    architect = pull.report('architectural-review', findings, [considers(review)])
    return pull, review, architect


def corrected(*findings, proposals=None):
    pull, review, architect = opened(*findings)
    pull.head = H2
    correction = pull.report('correction-report', proposals or [proposal(f['id']) for f in findings],
                             [responds_to(architect)])
    return pull, architect, correction


def state(result, local_id):
    return next(i['state'] for i in result['findings']['items'] if i['key'].endswith(f':{local_id}'))


def eligible(result):
    return [t['name'] for t in result['transitions'] if t['eligible']]


def vertical(pull, observe, journal):
    # 1-2. Blocking finding at H1 -> correction.
    pull.report('implementation-report')
    result = observe.next()
    assert result['next'] == 'technical_review' and not result['merge_ready']
    review = pull.report('technical-review', [finding()])
    result = observe.next()
    assert result['next'] == 'corrections'
    first = pull.report('architectural-review', [finding()], [considers(review)])
    result = observe.next()
    key = f"{REPO}:pr{PR}:{pull.reports[1]['report_id']}:RV-01"
    assert [i['key'] for i in result['findings']['items']] == [key]  # one problem, two reports
    assert result['findings']['correctable_blocking_findings_present'] is True
    assert result['next'] == 'corrections' and eligible(result) == ['request_correction']

    # The correction is under way: no equivalent dispatch is suggested.
    pull.closing = [595]
    operation = journal.reserve(operation_key='w07', capability='dispatch_developer',
                                target=f'{REPO}#595', resource=ResourceRef('n', 'k', 'a'))[0]['operation_id']
    result = observe.next()
    assert result['findings']['correction_in_progress'] is True
    assert result['next'] == 'await_operation' and eligible(result) == []

    # 3-4. Correction at H2 -> reassessment, never a resolution.
    pull.head = H2
    correction = pull.report('correction-report', [proposal()], [responds_to(first)])
    assert observe.next()['next'] == 'await_operation'  # the writer may still be active
    journal.mark(operation, 'submitted')
    journal.mark(operation, 'worker_completed')
    result = observe.next()
    assert result['findings']['correction_delivery_verified'] is True
    assert result['findings']['all_required_findings_resolved'] is False
    assert result['next'] == 'reassessment' and eligible(result)[0] == 'request_reassessment'

    # 5-6. Reassessed and still open -> back to correction.
    second = pull.report('architectural-reassessment', [finding(status='PARTIALLY_RESOLVED')],
                         [supersedes(first), considers(correction)])
    result = observe.next()
    assert state(result, 'RV-01') == 'open'
    assert result['findings']['reassessment_required'] is False
    assert result['next'] == 'corrections' and not result['merge_ready']

    # 7. New evidence at the same snapshot resolves it, while CI is still pending.
    pull.checks = PENDING
    pull.report('architectural-reassessment', [finding(status='RESOLVED')],
                [supersedes(second), considers(correction)])
    result = observe.next()
    assert state(result, 'RV-01') == 'resolved'
    assert result['findings']['all_required_findings_resolved'] is True
    assert result['next'] == 'gates_pending' and 'checks_pending' in result['blocked']

    # 8-9. Every gate proven; H1 reports stay published and do not block.
    pull.checks = PASSED
    result = observe.next()
    assert result['merge_ready'] is True and result['next'] == 'maintainer_review'
    assert eligible(result) == ['request_merge_decision']
    assert result['transitions'][-1]['human_only'] is True
    assert result['stale_reports'] == 3 and result['requires_revalidation'] is False
    assert result['findings']['items'][0]['key'] == key
    assert len(result['findings']['items'][0]['history']) == 3
    assert result['rejected_reports'] == []
    return result


def test_vertical_cycle_to_human_decision(tmp_path):
    pull = PullRequest()
    observe = Observer(pull, tmp_path)
    result = vertical(pull, observe, observe.journal)
    # 10. A restart, in any collection order, reaches the same decision.
    pull.comments.reverse()
    pull.reviews.reverse()
    again = Observer(pull, tmp_path).next()
    for field in ('next', 'merge_ready', 'transitions', 'findings', 'blocked', 'assessment'):
        assert again[field] == result[field]
    assert all(call[:2] == ['pr', 'view'] or call[0] == 'api' for call in pull.calls)


@pytest.mark.skipif(installed_validator() is None, reason='SAWE_ACP_PYTHON with the installed validator')
def test_vertical_cycle_under_the_installed_validator(tmp_path):
    script, python = installed_validator()
    pull = PullRequest()
    observe = Observer(pull, tmp_path, acp_validator=script, acp_validator_python=python)
    vertical(pull, observe, observe.journal)


# --- P1-43 / P1-44: a link is not a conclusion -------------------------------

def test_reassessment_silent_about_a_finding_does_not_resolve_it(tmp_path):
    pull, architect, correction = corrected(finding())
    pull.report('architectural-reassessment', [], [supersedes(architect), considers(correction)])
    result = Observer(pull, tmp_path).next()
    assert state(result, 'RV-01') == 'awaiting_reassessment'
    assert result['next'] == 'reassessment' and not result['merge_ready']


def test_resolution_citing_no_published_evidence_is_unknown(tmp_path):
    pull, architect, correction = corrected(finding())
    pull.report('architectural-reassessment', [{**finding(status='RESOLVED'), 'evidence_ids': ['E-99']}],
                [supersedes(architect), considers(correction)])
    result = Observer(pull, tmp_path).next()
    assert state(result, 'RV-01') == 'unknown'
    assert result['findings']['all_required_findings_resolved'] is None
    assert not result['merge_ready']


def test_reassessment_without_references_does_not_reach_the_origin(tmp_path):
    pull, _, _ = corrected(finding())
    pull.report('architectural-reassessment', [finding(status='RESOLVED')], [supersedes(('issue_comment', 1))])
    result = Observer(pull, tmp_path).next()
    states = [i['state'] for i in result['findings']['items']]
    assert sorted(states) == ['awaiting_reassessment', 'resolved']
    assert not result['merge_ready']


def test_maintainer_can_state_a_missing_relation(tmp_path):
    pull, architect, correction = corrected(finding())
    pull.report('architectural-reassessment', [finding(status='RESOLVED')], [supersedes(('issue_comment', 1))])
    ids = [r['report_id'] for r in pull.reports]
    result = Observer(pull, tmp_path, report_links={ids[-1]: {'supersedes': [ids[2]], 'considers': [ids[3]]}}).next()
    assert result['merge_ready'] is True


def test_consolidated_duplicate_is_one_pending_finding(tmp_path):
    pull = PullRequest()
    pull.report('implementation-report')
    review = pull.report('technical-review', [finding('RV-01')])
    pull.report('architectural-review', [finding('RV-01'), finding('AR-01')], [considers(review)])
    origin, consolidation = (r['report_id'] for r in pull.reports[1:])
    links = {f'{REPO}:pr{PR}:{consolidation}:AR-01': f'{REPO}:pr{PR}:{origin}:RV-01'}
    assert len(Observer(pull, tmp_path).next()['findings']['items']) == 2
    items = Observer(pull, tmp_path, finding_links=links).next()['findings']['items']
    assert [i['key'] for i in items] == [f'{REPO}:pr{PR}:{origin}:RV-01']
    assert [o['local_id'] for o in items[0]['observations']] == ['AR-01', 'RV-01']
    broken = Observer(pull, tmp_path, finding_links={'typo': 'x'}).next()
    assert broken['findings']['gaps'] == [{'reason': 'unknown_finding_link', 'source': 'typo'}]


# --- P1-46: partial results --------------------------------------------------

def test_partial_resolution_keeps_each_finding_explicit(tmp_path):
    pull, architect, correction = corrected(finding('RV-01'), finding('RV-02'))
    second = pull.report('architectural-reassessment', [finding('RV-01', 'RESOLVED')],
                         [supersedes(architect), considers(correction)])
    result = Observer(pull, tmp_path).next()
    assert (state(result, 'RV-01'), state(result, 'RV-02')) == ('resolved', 'awaiting_reassessment')
    assert result['findings']['reassessment_required'] is True
    assert result['next'] == 'reassessment' and not result['merge_ready']

    pull.report('architectural-reassessment', [finding('RV-01', 'RESOLVED'), finding('RV-02')],
                [supersedes(second), considers(correction)])
    result = Observer(pull, tmp_path).next()
    assert (state(result, 'RV-01'), state(result, 'RV-02')) == ('resolved', 'open')
    assert result['next'] == 'corrections'


def test_correction_covering_one_of_two_findings(tmp_path):
    pull, architect, correction = corrected(
        finding('RV-01'), finding('RV-02'), proposals=[proposal('RV-01'), proposal('RV-02', 'DEFERRED')])
    result = Observer(pull, tmp_path).next()
    assert (state(result, 'RV-01'), state(result, 'RV-02')) == ('awaiting_reassessment', 'revalidation_required')
    assert result['findings']['all_required_findings_resolved'] is False


def test_disputed_finding_goes_to_the_assessor_not_back_to_the_developer(tmp_path):
    pull, review, architect = opened(finding())
    pull.report('correction-report', [proposal(value='DISPUTED')], [responds_to(architect)])
    result = Observer(pull, tmp_path).next()
    assert result['next'] == 'reassessment'
    assert result['findings']['correction_delivery_verified'] is False


def test_blocked_delivery_corrects_nothing(tmp_path):
    pull, review, architect = opened(finding())
    pull.report('correction-report', [proposal()], [responds_to(architect)],
                delivery={'state': 'BLOCKED', 'ci': 'UNKNOWN'})
    assert Observer(pull, tmp_path).next()['next'] == 'corrections'


# --- P1-45: only accepted evidence -------------------------------------------

@pytest.mark.parametrize('changes, reason, foreign', [
    ({'pr': PR + 1}, 'pr_mismatch', True),
    ({'repository': 'A11yDevs/acessilia-toolbox'}, 'repository_mismatch', True),
    ({'protocol_version': '2.0'}, 'unknown_version', False),
    ({'role': 'developer'}, 'role_mismatch', False),
])
def test_unusable_reports_support_no_fact(tmp_path, changes, reason, foreign):
    pull, architect, correction = corrected(finding())
    observe = Observer(pull, tmp_path)
    before = observe.next()
    pull.report('architectural-reassessment', [finding(status='RESOLVED')],
                [supersedes(architect), considers(correction)], **changes)
    after = observe.next()
    assert after['findings']['items'] == before['findings']['items']
    assert not after['merge_ready']
    assert [r['reasons'] for r in after['rejected_reports']] == [[reason]]
    assert after['findings']['reconciliation_required'] is not foreign


def test_conflicting_uuid_blocks_until_a_later_assessment_considers_it(tmp_path):
    pull, architect, correction = corrected(finding())
    same = '123e4567-e89b-42d3-a456-426614174000'
    common = [supersedes(architect), considers(correction)]
    a = pull.report('architectural-reassessment', [finding(status='RESOLVED')], common, report_id=same)
    b = pull.report('architectural-reassessment', [finding()], common, report_id=same)
    result = Observer(pull, tmp_path).next()
    assert same not in result['findings']['assessments']
    assert {g['reason'] for g in result['findings']['gaps']} == {'conflicting_report_id'}
    assert not result['merge_ready']

    pull.report('architectural-reassessment', [finding(status='RESOLVED')], common + [considers(a)])
    assert not Observer(pull, tmp_path).next()['merge_ready']  # one version was not considered
    pull.reports.pop()
    pull.comments.pop()
    pull.report('architectural-reassessment', [finding(status='RESOLVED')],
                common + [considers(a), considers(b)])
    assert Observer(pull, tmp_path).next()['merge_ready'] is True


def test_malformed_report_may_hide_a_blocker(tmp_path):
    pull, _, _ = opened()
    assert Observer(pull, tmp_path).next()['merge_ready'] is True
    pull.post('<!-- acessilia-agent-report: json\n{"report_type": "technical-review", \n-->\n\nText')
    result = Observer(pull, tmp_path).next()
    assert result['findings']['all_required_findings_resolved'] is None
    assert result['next'] == 'reconciliation' and not result['merge_ready']


def test_other_html_comments_are_not_reports(tmp_path):
    pull, _, _ = opened()
    pull.post('<!-- {"bot": "renovate"} -->\n<!-- {broken} -->\n<!-- plain -->\ntext')
    assert Observer(pull, tmp_path).next()['merge_ready'] is True


def test_validator_runs_once_per_report_and_its_failure_is_not_a_verdict(tmp_path):
    pull, _, _ = opened(finding())
    pull.post(pull.comments[0]['body'])  # identical republication
    log, script = tmp_path / 'log', tmp_path / 'validator.py'
    script.write_text(f"import json,sys\nopen({str(log)!r},'a').write(json.load(open(sys.argv[1]))['report_id']+'\\n')\n")
    alone = Observer(pull, tmp_path, acp_validator=str(script))
    alone.compared = False
    alone.next()
    assert sorted(log.read_text().split()) == sorted(r['report_id'] for r in pull.reports)

    script.write_text("import sys\nsys.exit('Dependency missing: jsonschema')\n")
    result = Observer(pull, tmp_path, acp_validator=str(script)).next()
    assert result['acp_validation']['status'] == 'unavailable'
    assert 'Dependency missing' in result['acp_validation']['detail']
    assert result['rejected_reports'] == []
    assert_only_observed(result, pull)


# --- P1-50: without normative validation reports are shown, not believed -----

def assert_only_observed(result, pull):
    assert len(result['publication']) == len(pull.reports)
    assert not any(p['verified'] for p in result['publication'])
    assert result['completed_stages'] == [] and result['assessment']['primary'] is None
    assert result['findings']['items'] == []
    assert {g['reason'] for g in result['findings']['gaps']} == {'not_normatively_verified'}
    assert (result['next'], result['next_kind']) == ('reconciliation', 'reconciliation')
    assert not result['merge_ready']


def test_reports_without_a_configured_validator_prove_nothing(tmp_path):
    pull, _, _ = opened()
    assert Observer(pull, tmp_path).next()['merge_ready'] is True
    result = Observer(pull, tmp_path, acp_validator=None).next()
    assert result['acp_validation'] == {'status': 'not_configured', 'detail': None}
    assert_only_observed(result, pull)


# --- P1-48: a pending stage is not a recommendation --------------------------

def test_reported_lifecycle_without_a_conclusion_is_not_a_merge_decision(tmp_path):
    pull = PullRequest()
    pull.report('technical-review')
    result = Observer(pull, tmp_path, lifecycle=['technical_review']).next()
    assert result['pending_stage'] is None and not result['merge_ready']
    assert (result['next'], result['next_kind']) == ('gates_pending', 'waiting')


@pytest.mark.parametrize('capability', ['dispatch_developer', 'notify'])
def test_running_operation_holds_the_pending_stage(tmp_path, capability):
    pull = PullRequest()
    observe = Observer(pull, tmp_path)
    result = observe.next()
    assert (result['next'], result['next_kind']) == ('implementation', 'pending_stage')
    observe.journal.reserve(operation_key='w02', capability=capability, target=f'{REPO}#{PR}',
                            resource=ResourceRef('n', 'k', 'a'))
    result = observe.next()
    assert (result['next'], result['next_kind']) == ('await_operation', 'waiting')
    assert result['pending_stage'] == 'implementation'  # still visible


def test_favourable_conclusion_waits_for_a_running_operation(tmp_path):
    pull, _, _ = opened()
    observe = Observer(pull, tmp_path)
    observe.journal.reserve(operation_key='x', capability='notify', target=f'{REPO}#{PR}', resource=ResourceRef('n', 'k', 'a'))
    result = observe.next()
    assert (result['next'], result['next_kind'], result['merge_ready']) == ('await_operation', 'waiting', False)


# --- P1-49: each ACP relation keeps its own meaning --------------------------

def test_reviewer_considering_the_architect_replaces_nothing(tmp_path):
    pull = PullRequest()
    pull.report('implementation-report')
    review = pull.report('technical-review')
    architect = pull.report('architectural-review', [finding('AR-01')], [considers(review)])
    conclusion = pull.reports[-1]['report_id']
    second = pull.report('technical-review', [finding('AR-01', 'RESOLVED')],
                         [supersedes(review), considers(architect)])
    result = Observer(pull, tmp_path).next()
    assert result['findings']['conclusions'] == [conclusion]
    assert result['assessment']['primary'] == 'MERGE_NOT_RECOMMENDED'
    assert state(result, 'AR-01') == 'unknown'  # two standing opinions
    assert eligible(result) == ['request_consolidation']
    pull.report('architectural-reassessment', [finding('AR-01', 'RESOLVED')],
                [supersedes(architect), considers(second)])
    assert Observer(pull, tmp_path).next()['merge_ready'] is True


def test_architect_considering_its_own_report_does_not_replace_it(tmp_path):
    pull, review, architect = opened(finding())
    first = pull.reports[-1]['report_id']
    pull.report('architectural-review', [finding(status='RESOLVED')], [considers(review), considers(architect)])
    result = Observer(pull, tmp_path).next()
    assert first in result['findings']['conclusions'] and len(result['findings']['conclusions']) == 2
    assert 'conflicting_decisions' in result['blocked'] and not result['merge_ready']


def test_answering_a_conclusion_does_not_weaken_it(tmp_path):
    pull, _, architect = opened(finding())
    before = Observer(pull, tmp_path).next()
    pull.report('correction-report', [proposal()], [responds_to(architect)])
    after = Observer(pull, tmp_path).next()
    assert after['findings']['conclusions'] == before['findings']['conclusions']
    assert after['assessment']['primary'] == 'MERGE_NOT_RECOMMENDED'


def test_assessment_must_consider_the_correction_itself(tmp_path):
    pull, architect, correction = corrected(finding())
    # A second answer at the same snapshot that this assessment did not consider.
    pull.report('correction-report', [proposal()], [responds_to(architect), considers(correction)])
    pull.report('architectural-reassessment', [finding()], [supersedes(architect), considers(correction)])
    assert state(Observer(pull, tmp_path).next(), 'RV-01') == 'awaiting_reassessment'


def test_supersedes_across_roles_is_reported_not_applied(tmp_path):
    pull = PullRequest()
    pull.report('implementation-report')
    review = pull.report('technical-review', [finding()])
    pull.report('architectural-review', [finding(status='RESOLVED')], [supersedes(review)])
    result = Observer(pull, tmp_path).next()
    assert {g['reason'] for g in result['findings']['gaps']} == {'supersedes_other_role'}
    assert state(result, 'RV-01') == 'unknown' and not result['merge_ready']


# --- P1-51: a finished worker is not a met objective -------------------------

def test_finished_worker_without_delivery_is_reconciled_not_dispatched_again(tmp_path):
    pull, _, architect = opened(finding())
    for item in [*pull.comments, *pull.reviews]:  # published before the operation
        item['createdAt' if 'createdAt' in item else 'submittedAt'] = '2020-01-01T00:00:00Z'
    pull.closing = [595]
    observe = Observer(pull, tmp_path)
    journal = observe.journal
    operation = journal.reserve(operation_key='w07', capability='dispatch_developer', target=f'{REPO}#595',
                                resource=ResourceRef('n', 'k', 'a'))[0]['operation_id']
    journal.mark(operation, 'submitted')
    assert observe.next()['operations'][0]['worker'] == 'may_be_running'
    journal.mark(operation, 'worker_completed')
    result = observe.next()
    assert result['operations'][0]['objective'] == 'unproven'
    assert state(result, 'RV-01') == 'open'
    assert 'request_correction' not in eligible(result)
    assert (result['next'], result['next_kind']) == ('reconciliation', 'reconciliation')

    pull.head = H2
    pull.report('correction-report', [proposal()], [responds_to(architect)])
    result = observe.next()
    assert result['next'] == 'reassessment'
    assert result['operations'][0] == {
        'operation_id': operation, 'capability': 'dispatch_developer', 'state': 'worker_completed',
        'worker': 'finished', 'objective': 'delivery_consistent',
        'consistent_deliveries': [pull.reports[-1]['report_id']],
        'findings': [result['findings']['items'][0]['key']]}
    assert journal.get(operation)['state'] == 'worker_completed'  # never promoted by inference


# --- P1-47: unknown is not false ---------------------------------------------

@pytest.mark.parametrize('broken', [
    {k: v for k, v in finding().items() if k != 'blocking'},
    {**finding(), 'blocking': 'false'},
    {**finding(), 'status': 'FIXED'},
    {**finding(), 'status': 'NOT_VERIFIABLE'},
])
def test_unreadable_condition_stays_unknown(tmp_path, broken):
    pull, review, _ = opened()
    pull.reports.clear()
    pull.report('architectural-review', [dict(finding(), id='AR-01', blocking=False)], [considers(review)])
    data = {**pull.reports[0], 'report_id': '123e4567-e89b-42d3-a456-426614174001',
            'findings': [{**broken, 'id': 'AR-02'}]}
    data['assessment'] = {**data['assessment'], 'verdict': 'MERGE_RECOMMENDED'}
    pull.comments[-2:] = []
    pull.post(envelope(data))
    facts = Observer(pull, tmp_path).next()['findings']
    assert facts['correctable_blocking_findings_present'] is None
    assert facts['all_required_findings_resolved'] is None


def test_unknown_base_proves_nothing(tmp_path):
    pull, review, _ = opened(finding())
    pull.base = None
    result = Observer(pull, tmp_path).next()
    facts = result['findings']
    assert facts['correctable_blocking_findings_present'] is None
    assert facts['all_required_findings_resolved'] is None
    assert result['next'] == 'unknown' and not result['merge_ready'] and result['transitions'] == []


# --- Snapshot changes, recurrence and gates ----------------------------------

def test_resolution_must_be_revalidated_at_a_new_snapshot(tmp_path):
    pull, architect, correction = corrected(finding())
    final = pull.report('architectural-reassessment', [finding(status='RESOLVED')],
                        [supersedes(architect), considers(correction)])
    assert Observer(pull, tmp_path).next()['merge_ready'] is True
    for head, base in ((H3, BASE), (H2, 'e' * 40)):
        pull.head, pull.base = head, base
        result = Observer(pull, tmp_path).next()
        assert state(result, 'RV-01') == 'revalidation_required'
        assert result['findings']['all_required_findings_resolved'] is None  # not reopened
        assert result['next'] == 'reassessment' and result['requires_revalidation'] is True
    pull.report('architectural-reassessment', [finding(status='RESOLVED')], [supersedes(final)])
    assert Observer(pull, tmp_path).next()['merge_ready'] is True


def test_new_head_without_a_report_is_revalidated_not_corrected_again(tmp_path):
    pull, _, _ = opened(finding())
    pull.head = H2
    result = Observer(pull, tmp_path).next()
    assert eligible(result)[0] == 'request_revalidation'
    assert 'request_correction' not in eligible(result)


def test_new_finding_after_resolution_blocks(tmp_path):
    pull, architect, correction = corrected(finding())
    final = pull.report('architectural-reassessment', [finding(status='RESOLVED')],
                        [supersedes(architect), considers(correction)])
    review = pull.report('technical-review', [finding(status='RESOLVED'), finding('RV-02')],
                         [considers(final), considers(correction)])
    result = Observer(pull, tmp_path).next()
    assert (state(result, 'RV-01'), state(result, 'RV-02')) == ('resolved', 'open')
    assert result['next'] == 'corrections' and not result['merge_ready']


def test_review_the_architect_did_not_consider_requires_consolidation(tmp_path):
    pull, _, _ = opened()
    assert Observer(pull, tmp_path).next()['merge_ready'] is True
    pull.report('technical-review', [])
    result = Observer(pull, tmp_path).next()
    assert eligible(result) == ['request_consolidation'] and not result['merge_ready']


def test_disagreeing_assessments_are_not_resolved_by_recency(tmp_path):
    pull, review, architect = opened(finding())
    pull.report('architectural-review', [finding(status='RESOLVED')], [considers(review)])
    result = Observer(pull, tmp_path).next()
    assert state(result, 'RV-01') == 'unknown'
    assert 'conflicting_decisions' in result['blocked'] and not result['merge_ready']


def test_additional_review_is_requested_then_consolidated(tmp_path):
    pull = PullRequest()
    pull.report('implementation-report')
    review = pull.report('technical-review')
    assessment = {'technical': 'NO_BLOCKERS', 'ci': 'PASSED', 'administrative': 'READY',
                  'verdict': 'AWAITING_VALIDATION', 'additional_reviewer_required': True,
                  'reviewer_reason': 'Synthetic.'}
    architect = pull.report('architectural-review', [], [considers(review)], assessment=assessment)
    assert Observer(pull, tmp_path).next()['next'] == 'technical_review'
    second = pull.report('technical-review', [], [supersedes(review)])
    result = Observer(pull, tmp_path).next()
    assert eligible(result) == ['request_consolidation']
    pull.report('architectural-reassessment', [], [supersedes(architect), considers(second)])
    assert Observer(pull, tmp_path).next()['merge_ready'] is True


@pytest.mark.parametrize('field, value', [
    ('checks', PENDING), ('checks', []), ('draft', True), ('draft', None),
    ('mergeable', 'CONFLICTING'), ('mergeable', 'UNKNOWN'), ('state', 'CLOSED')])
def test_gates_hold_readiness_without_calling_the_developer(tmp_path, field, value):
    pull, _, _ = opened(finding('RV-01', blocking=False))
    assert Observer(pull, tmp_path).next()['merge_ready'] is True
    setattr(pull, field, value)
    result = Observer(pull, tmp_path).next()
    assert not result['merge_ready']
    assert result['next'] in ('gates_pending', 'closed_unmerged')


def test_impediment_without_correctable_finding_is_not_a_correction(tmp_path):
    pull = PullRequest()
    pull.report('implementation-report')
    review = pull.report('technical-review')
    pull.report('architectural-review', [], [considers(review)],
                assessment={'technical': 'NO_BLOCKERS', 'ci': 'FAILED', 'administrative': 'READY',
                            'verdict': 'MERGE_NOT_RECOMMENDED', 'additional_reviewer_required': False,
                            'reviewer_reason': 'Synthetic.'})
    assert Observer(pull, tmp_path).next()['next'] == 'gates_pending'


def test_operations_are_attributed_by_capability_target_and_association(tmp_path):
    pull, _, _ = opened(finding())
    observe = Observer(pull, tmp_path)
    journal = observe.journal
    journal.reserve(operation_key='x', capability='dispatch_developer', target=f'{REPO}#1', resource=ResourceRef('n', 'k', 'x'))
    assert observe.next()['findings']['correction_in_progress'] is False  # unrelated work
    unproven = Observer(pull, tmp_path, issue=1).next()
    assert unproven['findings']['correction_in_progress'] is None
    assert unproven['next'] == 'reconciliation'
    journal.reserve(operation_key='y', capability='notify', target=f'{REPO}#{PR}', resource=ResourceRef('n', 'k', 'y'))
    result = observe.next()
    assert result['findings']['correction_in_progress'] is False
    assert 'pending_operations' in result['blocked'] and result['next'] == 'corrections'


def test_profile_transitions_are_validated_and_cannot_weaken_readiness(tmp_path):
    pull, _, _ = opened(finding())
    merge = {'name': 'ask', 'stage': 'maintainer_review', 'human_only': True,
             'requires': {'merge_recommended': True}}

    def run(transitions):
        observer = Observer(pull, tmp_path, transitions=transitions)
        return OrcaRuntime(github=GitHub(runner=pull.gh)).next(observer.journal, observer.profile, PR)
    assert run([merge])['transitions'][0]['eligible'] is False
    for bad in ([{'name': 'x'}], [{'name': 'x', 'requires': {}}], [{'name': 'x', 'requires': {'typo': True}}],
                [merge, merge], [{**merge, 'requires': {'all_required_findings_resolved': False}}], 'x'):
        with pytest.raises(ValueError):
            run(bad)
