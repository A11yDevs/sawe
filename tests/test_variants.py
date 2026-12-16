"""Lifecycle variants, follow-up deliveries, required checks and the compact view,
through ``OrcaRuntime.next()`` with the profiles shipped in ``integration``."""
import json
from pathlib import Path

import pytest

from sawe_orca.github import GitHubError
from sawe.work_unit import ResourceRef
from acp_fixtures import (H2, H3, PASSED, PENDING, REPO, Observer, PullRequest, considers, finding, proposal, responds_to,
                          supersedes)
from sawe_dev.projection import compact
from sawe_dev.variants import select
from sawe_dev.lifecycle import configured_checks

PROFILES = Path(__file__).parents[1] / 'integration/profiles'
VARIANTS = json.loads((PROFILES / 'acessilia-observe.json').read_text())['config']['variants']


def work(tmp_path, title, *files, **config):
    pull = PullRequest()
    pull.title, pull.files = title, list(files) or ['src/a.py']
    pull.body = '## Why\n\nArchitectural impact: none\n'
    return pull, Observer(pull, tmp_path, variants=VARIANTS, **config)


def decision(result):
    return result['next'], result['next_kind'], result['merge_ready']


ASK = ('maintainer_review', 'action', True)


def pending(stage):
    return stage, 'pending_stage', False


@pytest.mark.parametrize('title, path, reviews', [
    ('feat: x', 'src/a.py', ['technical-review', 'architectural-review']),
    ('security: x', 'src/a.py', ['technical-review', 'architectural-review']),
    ('fix(core): x', 'src/a.py', ['technical-review']),
    ('refactor: x', 'src/a.py', ['technical-review']),
    ('perf: x', 'src/a.py', ['technical-review']),
    ('chore: x', 'uv.lock', ['technical-review']),
    ('test: x', 'libs/core/tests/test_a.py', ['technical-review']),
    ('docs: x', 'docs/a.md', []),
    ('ci: x', '.github/workflows/ci.yml', ['architectural-review']),
    # Architecture and public contract always pass by the Architect, whatever the class.
    ('docs: x', 'docs/adr/0001-a.md', ['architectural-review']),
    ('fix: x', 'libs/core/src/planning/schemas/a.json', ['technical-review', 'architectural-review']),
    ('refactor!: x', 'src/a.py', ['technical-review', 'architectural-review']),
])
def test_each_class_asks_for_its_own_stages(tmp_path, title, path, reviews):
    pull, observe = work(tmp_path, title, path)
    stage = {'technical-review': 'technical_review', 'architectural-review': 'architectural_review'}
    assert decision(observe.next()) == pending('implementation')
    pull.report('implementation-report')
    last = None
    for review in reviews:
        assert decision(observe.next()) == pending(stage[review])
        last = pull.report(review, references=[considers(last)] if last else [])
    result = observe.next()
    assert decision(result) == ASK
    assert result['work_class']['status'] == 'verified'


def test_class_without_architect_returns_to_the_reviewer_when_head_moves(tmp_path):
    pull, observe = work(tmp_path, 'fix: x')
    pull.report('implementation-report')
    review = pull.report('technical-review')
    pull.head = H2
    result = observe.next()
    assert decision(result) == ('technical_review', 'action', False)
    assert result['pending_stage'] == 'implementation'  # nobody reported delivering this HEAD
    pull.report('technical-review', references=[supersedes(review)])
    assert decision(observe.next()) == pending('implementation')
    pull.report('implementation-report')
    assert decision(observe.next()) == ASK


@pytest.mark.parametrize('conclusion', ['architectural-reassessment', 'architectural-review'])
def test_any_corrected_finding_of_a_fix_is_assessed_by_the_architect(tmp_path, conclusion):
    pull, observe = work(tmp_path, 'fix: x')
    pull.report('implementation-report')
    review = pull.report('technical-review', [finding(blocking=False)])
    assert decision(observe.next()) == ASK  # nothing obliges correcting it
    pull.head = H2
    correction = pull.report('correction-report', [proposal()], [responds_to(review)])
    assert decision(observe.next()) == pending('reassessment')  # W07 -> W08
    pull.report(conclusion, [finding(status='RESOLVED')], [considers(review), considers(correction)])
    assert decision(observe.next()) == ASK


def test_mixed_classes_follow_the_most_restrictive_path(tmp_path):
    pull, observe = work(tmp_path, 'docs: x', 'docs/a.md', 'tests/test_a.py')
    pull.report('implementation-report')
    result = observe.next()
    assert decision(result) == pending('technical_review')
    assert result['work_class']['mixed_with'] == ['test']
    pull.files.append('.github/workflows/ci.yml')
    pull.report('technical-review')
    assert decision(observe.next()) == pending('architectural_review')


def test_corrected_blocker_of_a_fix_is_reassessed_by_the_architect(tmp_path):
    pull, observe = work(tmp_path, 'fix: x')
    pull.report('implementation-report')
    review = pull.report('technical-review', [finding()])
    assert decision(observe.next()) == ('corrections', 'action', False)
    pull.head = H2
    correction = pull.report('correction-report', [proposal()], [responds_to(review)])
    assert decision(observe.next()) == ('reassessment', 'action', False)  # W08
    pull.report('architectural-reassessment', [finding(status='RESOLVED')], [considers(review), considers(correction)])
    assert decision(observe.next()) == ASK


def test_unreviewed_class_is_never_ready_on_doubt(tmp_path):
    pull, observe = work(tmp_path, 'docs: x', 'docs/a.md')
    pull.report('implementation-report')
    assert decision(observe.next()) == ASK
    pull.head = H2  # the delivery reported is no longer the current one
    assert decision(observe.next()) == pending('implementation')
    pull.report('implementation-report', delivery={'state': 'BLOCKED', 'ci': 'PASSED'})
    result = observe.next()
    assert decision(result) == pending('implementation')
    assert result['impediments'] == {'stages_missing': 'report'}  # no review is claimed to be missing
    pull.report('implementation-report')
    assert decision(observe.next()) == ASK
    pull.report('technical-review', [finding()])  # a blocker nobody was asked for still counts
    assert decision(observe.next()) == ('corrections', 'action', False)


@pytest.mark.parametrize('title, files, changed, reason', [
    ('no class', ['docs/a.md'], None, 'class_not_declared'),
    ('docs,test(x): y', ['docs/a.md'], None, 'class_not_declared'),
    ('wip: x', ['docs/a.md'], None, 'class_not_configured'),
    ('docs: x', ['docs/a.md'], 250, 'paths_unknown'),
    ('docs: x', ['docs/a.md', 'src/a.py'], None, 'paths_outside_class'),
])
def test_unverifiable_class_asks_for_reconciliation_only_when_it_matters(tmp_path, title, files, changed, reason):
    pull, observe = work(tmp_path, title, *files)
    pull.changed = changed
    assert decision(observe.next()) == pending('implementation')  # every class needs it
    pull.report('implementation-report')
    result = observe.next()
    assert decision(result) == ('reconciliation', 'reconciliation', False)
    assert result['work_class']['reason'] == reason
    assert result['impediments']['classification_unresolved'] == 'human'
    review = pull.report('technical-review')
    assert observe.next()['next'] == 'reconciliation'
    pull.report('architectural-review', references=[considers(review)])
    assert decision(observe.next()) == ASK  # the strictest path was followed anyway


def test_scope_growing_after_the_review_changes_the_path(tmp_path):
    pull, observe = work(tmp_path, 'fix: x')
    pull.report('implementation-report')
    pull.report('technical-review')
    assert observe.next()['merge_ready'] is True
    pull.files.append('docs/adr/0001-a.md')
    result = observe.next()
    assert decision(result) == pending('architectural_review')
    assert result['work_class']['conditions'][0]['paths'] == ['docs/adr/0001-a.md']


def test_profile_without_variants_keeps_the_full_lifecycle(tmp_path):
    pull = PullRequest()
    pull.title = 'docs: x'
    pull.report('implementation-report')
    assert decision(Observer(pull, tmp_path).next()) == pending('technical_review')


@pytest.mark.parametrize('variants', [
    {}, {'classes': {}}, {'classes': {'docs': {'omits': ['typo']}}}, {'classes': {'docs': {'omit': []}}},
    {'classes': {'docs': {'omits': 'review'}}}, {'classes': {'docs': {'paths': []}}},
    {'classes': {'docs': {}}, 'conditions': [{'name': 'a', 'requires': ['review']}]},
    {'classes': {'docs': {}}, 'conditions': [{'name': 'a', 'paths': ['*'], 'requires': ['typo']}]},
])
def test_invalid_variants_are_refused(variants):
    with pytest.raises(ValueError):
        select(['review', 'merge'], variants, name='docs', paths=['a'])


def test_architect_before_the_reviewer_leaves_a_concrete_stage(tmp_path):
    pull, observe = work(tmp_path, 'feat: x')
    pull.report('implementation-report')
    first = pull.report('architectural-review')
    assert decision(observe.next()) == pending('technical_review')
    review = pull.report('technical-review')
    assert decision(observe.next()) == ('reassessment', 'action', False)  # the conclusion predates the review
    pull.report('architectural-reassessment', references=[supersedes(first), considers(review)])
    assert decision(observe.next()) == ASK


# Impact, operations and deliveries --------------------------------------------

@pytest.mark.parametrize('body, impact', [
    ('', 'unknown'), ('<!-- Architectural impact: none -->', 'unknown'),
    ('Architectural impact: none | present', 'unknown'),
    ('Architectural impact: none\nArchitectural impact: present', 'unknown'),
    ('Architectural impact: present', 'present'), ('- **Architectural impact:** None.', 'absent'),
])
def test_architect_is_dispensed_only_by_a_stated_absence_of_impact(tmp_path, body, impact):
    pull, observe = work(tmp_path, 'fix: x')
    pull.body = body
    pull.report('implementation-report')
    pull.report('technical-review')
    result = observe.next()
    assert result['work_class']['impact'] == impact
    assert decision(result) == (ASK if impact == 'absent' else pending('architectural_review'))
    assert ('impact_unknown' in result['impediments']) is (impact == 'unknown')


def test_statement_never_overrides_what_the_files_show(tmp_path):
    pull, observe = work(tmp_path, 'fix: x', 'docs/b.md')
    pull.renamed = {'docs/b.md': 'docs/adr/0001-a.md'}  # moved out of the protected path
    pull.report('implementation-report')
    pull.report('technical-review')
    result = observe.next()
    assert result['work_class']['impact'] == 'present'
    assert decision(result) == pending('architectural_review')


@pytest.mark.parametrize('moment', ['ready', 'revalidation', 'reassessment'])
def test_unproven_operation_holds_every_transition(tmp_path, moment):
    pull, observe = reviewed(tmp_path)
    if moment == 'revalidation':
        pull.head = H2
    elif moment == 'reassessment':
        review = pull.report('technical-review', [finding()])
        pull.report('correction-report', [proposal()], [responds_to(review)])
    expected = observe.next()
    assert expected['next_kind'] == 'action'
    for comment in pull.comments:  # everything published precedes the operation
        comment['createdAt'] = '2020-01-01T00:00:00Z'
    pull.closing = [595]
    journal = observe.journal
    operation = journal.reserve(operation_key='k', capability='dispatch_developer', target=f'{REPO}#595',
                                resource=ResourceRef('n', 'k', 'a'))[0]['operation_id']
    journal.mark(operation, 'submitted')
    journal.mark(operation, 'worker_completed')
    result = observe.next()
    assert decision(result) == ('reconciliation', 'reconciliation', False)
    assert result['selected_transition'] is None
    assert result['impediments']['operation_outcome_unproven'] == 'human'
    journal.mark(operation, 'committed')  # a human settled it
    assert decision(observe.next()) == decision(expected)


def test_delivery_chain_has_to_reach_the_current_head(tmp_path):
    pull, observe = work(tmp_path, 'feat: x')
    pull.report('implementation-report')
    review = pull.report('technical-review', [finding()])
    first = pull.report('architectural-review', [finding()], [considers(review)])
    pull.head = H3  # commits nobody reported, then assessed as they are
    resolved = [finding(status='RESOLVED')]
    second = pull.report('architectural-reassessment', resolved, [supersedes(first)])
    assert decision(observe.next()) == pending('implementation')
    # A correction that continues an undelivered HEAD does not close the gap...
    correction = pull.report('correction-report', [proposal()], [responds_to(first)], previous_head_sha=H2)
    third = pull.report('architectural-reassessment', resolved, [supersedes(second), considers(correction)])
    assert decision(observe.next()) == pending('implementation')
    # ...and one that continues the original delivery does, with no new implementation-report.
    correction = pull.report('correction-report', [proposal()], [responds_to(first)])
    pull.report('architectural-reassessment', resolved, [supersedes(third), considers(correction)])
    assert decision(observe.next()) == ASK


def test_base_moving_alone_asks_for_no_new_delivery(tmp_path):
    pull, observe = work(tmp_path, 'docs: x', 'docs/a.md')
    pull.report('implementation-report')
    pull.base = 'e' * 40
    assert decision(observe.next()) == ASK


# Follow-up deliveries --------------------------------------------------------

def test_follow_up_delivery_does_not_import_findings_of_another_pr(tmp_path):
    pull, observe = work(tmp_path, 'feat: x')
    item = {**proposal('AR-01'), 'reason': 'Raised on PR #313 and implemented here.'}
    delivery = pull.report('implementation-report', [item])
    result = observe.next()
    assert decision(result) == pending('technical_review')
    assert result['findings']['items'] == [] and result['findings']['gaps'] == []
    report = pull.reports[0]['report_id']
    record = {'kind': 'finding', 'report': report, 'id': 'AR-01', 'proposal': 'FIX_REPORTED', 'mentions': ['#313']}
    assert result['cited_evidence'] == [{**record, 'status': 'informative'}]  # prose alone proves no origin
    other = PullRequest()
    other.report('architectural-review', [finding('AR-01')], pr=313)
    pull.others[313] = other
    result = observe.next()
    assert result['cited_evidence'] == [{**record, 'status': 'external', 'source': {
        'repository': pull.reports[0]['repository'], 'pr': 313, 'reports': [other.reports[0]['report_id']]}}]
    assert decision(result) == pending('technical_review')  # its blocker stays in the other PR
    # An id assigned later in this PR is this PR's own finding, not the external one.
    review = pull.report('technical-review', [finding('RV-01')], [considers(delivery)])
    pull.report('architectural-review', [finding('AR-01'), finding('RV-01')], [considers(review), considers(delivery)])
    result = observe.next()
    assert decision(result) == ('corrections', 'action', False)
    assert {i['state'] for i in result['findings']['items']} == {'open'}


def test_untraceable_answer_to_this_pr_is_still_reconciled(tmp_path):
    pull, observe = work(tmp_path, 'feat: x')
    review = pull.report('technical-review', [finding('RV-01')])
    pull.report('implementation-report', [proposal('RV-09')], [responds_to(review)])
    result = observe.next()
    assert [g['reason'] for g in result['findings']['gaps']] == ['correction_finding_not_linked']
    assert [c['status'] for c in result['cited_evidence']] == ['unknown']


def test_answer_to_a_publication_not_found_is_unknown_unless_located_elsewhere(tmp_path):
    pull, observe = work(tmp_path, 'feat: x')
    other = PullRequest()
    review = other.report('technical-review', [finding('RV-01')], pr=313)
    item = {**proposal('RV-01'), 'reason': 'From #313.'}
    pull.report('implementation-report', [item], [responds_to(review)])
    result = observe.next()  # ACP references name this PR: a review may have been removed here
    assert decision(result) == ('reconciliation', 'reconciliation', False)
    assert {c['status'] for c in result['cited_evidence']} == {'unknown'}
    pull.others[313] = other
    result = observe.next()
    assert decision(result) == pending('technical_review')
    assert [c['status'] for c in result['cited_evidence'] if c['kind'] == 'finding'] == ['external']


def test_a_finding_of_another_pr_is_located_on_any_page_and_only_if_all_were_read(tmp_path):
    pull, observe = work(tmp_path, 'feat: x')
    other = PullRequest()
    for _ in range(100):
        other.post('Ordinary.', channel='review')
    review = other.report('technical-review', [finding('RV-01')], pr=313)
    pull.report('implementation-report', [{**proposal('RV-01'), 'reason': 'From #313.'}], [responds_to(review)])
    pull.others[313] = other
    told = other.published
    assert [c['status'] for c in observe.next()['cited_evidence'] if c['kind'] == 'finding'] == ['external']

    def failing(asked, size=100):
        if '{comments(' in asked['query']:  # the review is there, and what may say the same is not
            raise GitHubError('HTTP 502')
        return told(asked, size)
    other.published = failing
    assert {c['status'] for c in observe.next()['cited_evidence']} == {'unknown'}


# Required checks -------------------------------------------------------------

def reviewed(tmp_path, **config):
    pull, observe = work(tmp_path, 'fix: x', **config)
    pull.report('implementation-report')
    pull.report('technical-review')
    return pull, observe


@pytest.mark.parametrize('change, state, label, needs', [
    ({'checks': PASSED, 'ruleset': ['tests', 'sdk']}, {'tests': 'passed', 'sdk': 'missing'},
     'checks_missing', 'evidence'),
    ({'checks': PENDING}, {'tests': 'pending'}, 'checks_pending', 'wait'),
    ({'checks': [{'name': 'tests', 'status': 'COMPLETED', 'conclusion': 'FAILURE'}]}, {'tests': 'failed'},
     'checks_failed', 'correction'),
    ({'checks': [], 'held': ['CI']}, {'tests': 'missing'}, 'checks_approval_required', 'human'),
    ({'checks': []}, {'tests': 'missing'}, 'checks_missing', 'evidence'),
    ({'checks': [{'name': 'tests', 'status': 'COMPLETED', 'conclusion': 'ACTION_REQUIRED'}]},
     {'tests': 'action_required'}, 'checks_action_required', 'human'),
    ({'checks': PASSED, 'ruleset': None}, {}, 'required_checks_unknown', 'evidence'),
])
def test_required_checks_tell_apart_why_they_are_not_proven(tmp_path, change, state, label, needs):
    pull, observe = reviewed(tmp_path, required_checks=[])
    assert observe.next()['merge_ready'] is True
    for name, value in change.items():
        setattr(pull, name, value)
    result = observe.next()
    assert decision(result) == ('gates_pending', 'waiting', False)
    assert result['required_checks']['states'] == state
    assert result['impediments'] == {label: needs}


def test_profile_adds_checks_per_target_branch_and_cannot_remove_those_of_github(tmp_path):
    _, observe = reviewed(tmp_path, required_checks={'develop': ['sdk'], 'main': ['release']})
    assert observe.next()['required_checks']['states'] == {'tests': 'passed', 'sdk': 'missing'}
    with pytest.raises(ValueError):
        configured_checks({'required_checks': {'develop': 'tests'}}, 'develop')


def test_no_requirement_is_not_an_unknown_requirement(tmp_path):
    pull, observe = reviewed(tmp_path, required_checks=[])
    pull.ruleset = []
    pull.checks = [{'name': 'lint', 'status': 'COMPLETED', 'conclusion': 'FAILURE'}]
    result = observe.next()
    assert decision(result) == ASK
    assert result['required_checks']['status'] == 'not_required'
    assert result['gates']['ci'] == 'failed'  # the general state is still reported
    assert compact(result)['optional_checks'] == {'lint': 'failed'}
    pull.ruleset = None
    result = observe.next()
    assert result['required_checks']['status'] == 'unknown' and result['merge_ready'] is False


def run(name, conclusion, job, started, workflow='CI', status='COMPLETED'):
    return {'name': name, 'status': status, 'conclusion': conclusion, 'startedAt': started, 'workflowName': workflow,
            'detailsUrl': f'https://github.com/o/r/actions/runs/1/job/{job}'}


def test_required_check_belongs_to_one_application(tmp_path):
    pull, observe = reviewed(tmp_path, required_checks=[])
    pull.ruleset = [('tests', 15368)]
    pull.checks = [run('tests', 'SUCCESS', 7, '2026-01-01T00:00:00Z')]
    for applications, state in (({7: 15368}, 'passed'), ({7: 99}, 'missing'), ({}, 'unknown')):
        pull.applications = applications
        result = observe.next()
        assert result['required_checks']['states'] == {'tests': state}
        assert result['merge_ready'] is (state == 'passed')


@pytest.mark.parametrize('runs, state', [
    ([run('tests', 'FAILURE', 1, '2026-01-01T00:00:00Z'), run('tests', 'SUCCESS', 2, '2026-01-02T00:00:00Z')], 'passed'),
    ([run('tests', 'SUCCESS', 1, '2026-01-01T00:00:00Z'), run('tests', 'FAILURE', 2, '2026-01-02T00:00:00Z')], 'failed'),
    # A queued run has no real date yet, and another workflow is another check.
    ([run('tests', 'SUCCESS', 1, '2026-01-01T00:00:00Z'),
      run('tests', None, 2, '0001-01-01T00:00:00Z', status='QUEUED')], 'pending'),
    ([run('tests', 'FAILURE', 1, '2026-01-01T00:00:00Z'),
      run('tests', 'SUCCESS', 2, '2026-01-02T00:00:00Z', workflow='Other')], 'failed'),
])
def test_only_the_run_in_force_speaks_for_a_check(tmp_path, runs, state):
    pull, observe = reviewed(tmp_path, required_checks=[])
    pull.checks = runs
    assert observe.next()['required_checks']['states'] == {'tests': state}


def test_approved_workflow_is_no_longer_held(tmp_path):
    pull, observe = reviewed(tmp_path, required_checks=[])
    pull.checks = []
    held = {'name': 'CI', 'workflow_id': 1, 'event': 'pull_request', 'created_at': '2026-01-01T00:00:00Z',
            'conclusion': 'action_required'}
    pull.held = [{**held, 'created_at': '2026-01-02T00:00:00Z', 'conclusion': None}, held]
    assert 'checks_approval_required' not in observe.next()['impediments']


# Compact view ----------------------------------------------------------------

def test_compact_view_copies_the_decision_and_is_smaller(tmp_path):
    pull, observe = work(tmp_path, 'fix: x')
    pull.report('implementation-report')
    pull.report('technical-review', [finding()])
    pull.checks = PENDING
    result = observe.next()
    view = compact(result)
    for key in ('work_unit', 'next', 'next_kind', 'merge_ready', 'impediments'):
        assert view[key] == result[key]
    assert view['snapshot']['head'] == result['snapshot']['head']
    assert view['findings'] == {f"{pull.reports[1]['report_id']}:RV-01": 'open'}
    assert view['checks'] == {'tests': 'pending'}
    assert view['transition'] == result['selected_transition'] == 'request_correction'
    assert set(view['reports'].values()) == {'implementation-report', 'technical-review'}
    assert view == compact(json.loads(json.dumps(result)))
    assert len(json.dumps(view)) < len(json.dumps(result)) / 2
