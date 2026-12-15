"""Lifecycle variants, follow-up deliveries, required checks and the compact view,
through ``OrcaRuntime.next()`` with the profiles shipped in ``integration``."""
import json
from pathlib import Path

import pytest

from acp_fixtures import (H2, PASSED, PENDING, Observer, PullRequest, considers, finding, proposal, responds_to,
                          supersedes)
from sawe.projection import compact
from sawe.variants import select
from sawe_orca.runtime import _configured_checks

PROFILES = Path(__file__).parents[1] / 'integration/profiles'
VARIANTS = json.loads((PROFILES / 'acessilia-observe.json').read_text())['config']['variants']


def work(tmp_path, title, *files, **config):
    pull = PullRequest()
    pull.title, pull.files = title, list(files) or ['src/a.py']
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
    pull.report('technical-review', references=[supersedes(review)])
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


# Follow-up deliveries --------------------------------------------------------

@pytest.mark.parametrize('references', [[], [responds_to(('review', 6304592472))]])
def test_follow_up_delivery_does_not_import_findings_of_another_pr(tmp_path, references):
    pull, observe = work(tmp_path, 'feat: x')
    item = {**proposal('AR-01'), 'reason': 'Raised on PR #313 and implemented here.'}
    delivery = pull.report('implementation-report', [item], references)
    result = observe.next()
    assert decision(result) == pending('technical_review')
    assert result['findings']['items'] == [] and result['findings']['gaps'] == []
    report = pull.reports[0]['report_id']
    assert {'kind': 'finding', 'report': report, 'id': 'AR-01', 'proposal': 'FIX_REPORTED',
            'mentions': ['#313']} in result['external_references']
    assert len(result['external_references']) == 1 + len(references)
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
    assert result['external_references'] == []


# Required checks -------------------------------------------------------------

def reviewed(tmp_path, **config):
    pull, observe = work(tmp_path, 'fix: x', **config)
    pull.report('implementation-report')
    pull.report('technical-review')
    return pull, observe


@pytest.mark.parametrize('change, state, label, needs', [
    ({'checks': PASSED, 'ruleset': ['tests', 'sdk']}, {'tests': 'passed', 'sdk': 'missing'},
     'required_checks_unproven', 'evidence'),
    ({'checks': PENDING}, {'tests': 'pending'}, 'checks_pending', 'wait'),
    ({'checks': [{'name': 'tests', 'status': 'COMPLETED', 'conclusion': 'FAILURE'}]}, {'tests': 'failed'},
     'checks_failed', 'correction'),
    ({'checks': [], 'held': ['CI']}, {'tests': 'missing'}, 'checks_approval_required', 'human'),
    ({'checks': []}, {'tests': 'missing'}, 'checks_unknown', 'evidence'),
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
    assert result['impediments'][label] == needs


def test_profile_adds_checks_per_target_branch_and_cannot_remove_those_of_github(tmp_path):
    _, observe = reviewed(tmp_path, required_checks={'develop': ['sdk'], 'main': ['release']})
    assert observe.next()['required_checks']['states'] == {'tests': 'passed', 'sdk': 'missing'}
    with pytest.raises(ValueError):
        _configured_checks({'required_checks': {'develop': 'tests'}}, 'develop')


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
    assert set(view['reports'].values()) == {'implementation-report', 'technical-review'}
    assert view == compact(json.loads(json.dumps(result)))
    assert len(json.dumps(view)) < len(json.dumps(result)) / 2
