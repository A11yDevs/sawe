import json
import pytest

from sawe.work_unit import ResourceRef
from sawe_orca.evidence import acp_reports, invalid_envelopes
from sawe_dev import units
from sawe_dev.observation import reconstruct
from sawe.journal import Journal
from sawe.profile import ProjectProfile
from sawe_orca.github import GitHub
from sawe_orca.runtime import OrcaRuntime


HEAD = 'a' * 40
BASE = 'b' * 40


def envelope(report_type, head=HEAD, pr=7, repo='demo/repo', report_id=None, decision=None):
    import uuid
    data = {'protocol_version': '1.0',
            'report_id': report_id or str(uuid.uuid5(uuid.NAMESPACE_URL, report_type + head + str(pr))),
            'report_type': report_type, 'role': 'reviewer', 'repository': repo, 'pr': pr,
            'head_sha': head, 'base': {'ref': 'develop', 'sha': BASE}}
    if decision:
        data['decision'] = decision
    return f'<!-- {json.dumps(data)} -->\n\nParecer.'


def pull(comments, *, head=HEAD, base=BASE, state='OPEN', merged=None, draft=False, reviews=None, mergeable='MERGEABLE', checks=None):
    return {'number': 7, 'state': state, 'url': 'https://github.com/demo/repo/pull/7',
            'headRefOid': head, 'baseRefOid': base, 'baseRefName': 'develop', 'isDraft': draft,
            'mergedAt': merged, 'mergeable': mergeable, 'statusCheckRollup': checks or [],
            'comments': comments, 'reviews': reviews or []}


def answering(pulls):
    """GitHub with these PRs, by number: their state from ``gh pr view`` and what was published on them by pages."""
    def run(args):
        if args[1:3] != ['api', 'graphql']:
            return [] if args[1] == 'api' else {
                **pulls(int(args[3])), 'number': int(args[3]), 'url': f'https://github.com/demo/repo/pull/{args[3]}'}
        asked = dict(a.split('=', 1) for a in args[3:] if '=' in a)
        found, channel = pulls(int(asked['number'])), 'comments' if ' comments(' in asked['query'] else 'reviews'
        nodes = [{'id': item['url'], 'fullDatabaseId': str(n), 'includesCreatedEdit': False, **item}
                 for n, item in enumerate(found[channel], 1)]
        return {'data': {'repository': {'nameWithOwner': 'demo/repo', 'pullRequest': {
            'number': int(asked['number']), 'headRefOid': found['headRefOid'], 'baseRefOid': found['baseRefOid'], channel: {
            'totalCount': len(nodes), 'nodes': nodes, 'pageInfo': {'hasNextPage': False, 'endCursor': None}}}}}}
    return run


def test_evidence_extraction():
    comments = [{'body': envelope('technical-review'), 'url': 'u1'},
                {'body': '<!-- {"report_type": "technical-review"} -->', 'url': 'u2'},
                {'body': 'texto sem envelope', 'url': 'u3'}]
    reports = acp_reports(comments)
    assert [r['report_type'] for r in reports] == ['technical-review']
    assert len(invalid_envelopes(comments)) == 1


def test_reconstructs_next_transition():
    reports = acp_reports([{'body': envelope('implementation-report'), 'url': 'u1'},
                           {'body': envelope('technical-review'), 'url': 'u2'}])
    result = reconstruct(repository='demo/repo', pr=7, pull=pull([]), reports=reports,
                         lifecycle=('implementation', 'technical_review', 'architectural_review'),
                         report_stages={'implementation-report': 'implementation',
                                        'technical-review': 'technical_review'})
    assert result['delivered'] is True
    assert result['completed_stages'] == ['implementation', 'technical_review']
    assert result['next'] == 'architectural_review'


def test_stale_reports_do_not_count():
    reports = acp_reports([{'body': envelope('technical-review', head='b' * 40), 'url': 'u1'}])
    result = reconstruct(repository='demo/repo', pr=7, pull=pull([]), reports=reports,
                         lifecycle=('technical_review',),
                         report_stages={'technical-review': 'technical_review'})
    assert result['completed_stages'] == []
    assert result['historical_stages'] == ['technical_review']
    assert result['stale_reports'] == 1
    assert result['requires_revalidation'] is True
    assert 'revalidation_required' in result['blocked']
    assert result['next'] != 'technical_review'  # do not restart completed work


def test_merged_pr_is_terminal():
    result = reconstruct(repository='demo/repo', pr=7, pull=pull([], state='MERGED', merged='2026-12-14'),
                         reports=[], lifecycle=('technical_review',))
    assert result['merged'] is True and result['next'] == 'merged'


def test_draft_is_blocked():
    result = reconstruct(repository='demo/repo', pr=7, pull=pull([], draft=True), reports=[],
                         lifecycle=('technical_review',))
    assert 'draft' in result['blocked']


def test_work_unit_survives_restart(tmp_path):
    def found(_):
        return pull([{'body': envelope('technical-review'), 'url': 'u1'}])

    runtime = OrcaRuntime(github=GitHub(runner=answering(found)), validator=lambda report: True)
    profile = ProjectProfile(name='p', file=tmp_path / 'p.json', domain='demo',
                             config={'repository': 'demo/repo', 'lifecycle': ['technical_review'],
                                     'report_stages': {'technical-review': 'technical_review'}})
    journal = Journal(tmp_path / 'j.db')
    result = runtime.next(journal, profile, 7)
    assert result['pending_stage'] is None  # the stage is reported, but nothing is proven ready
    assert (result['next'], result['next_kind'], result['merge_ready']) == ('gates_pending', 'waiting', False)
    reopened = Journal(tmp_path / 'j.db')
    record = units.record(reopened, 'demo/repo#pr7')
    assert record and record['pr'] == 7 and record['profile'] == 'p'


def test_next_rejects_repository_mismatch(tmp_path):
    runtime = OrcaRuntime(github=GitHub(runner=answering(lambda _: pull([]))))
    profile = ProjectProfile(name='p', file=tmp_path / 'p.json', domain='demo',
                             config={'repository': 'demo/repo'})
    import pytest
    with pytest.raises(ValueError, match='does not match profile'):
        runtime.next(Journal(tmp_path / 'j.db'), profile, 7, repository='other/repo')


def test_cli_forwards_the_target_and_the_domain_reads_it(tmp_path, capsys):
    from sawe.cli import main
    from acp_fixtures import define_domain
    import json as _json
    profile = {'schema_version': 1, 'name': 'p', 'domain': 'software-development', 'config': {'repository': 'demo/repo'}}
    (tmp_path / 'profiles').mkdir()
    (tmp_path / 'profiles/p.json').write_text(_json.dumps(profile))
    define_domain(tmp_path)
    seen = {}

    class Runtime:
        domain = 'software-development'

        def next(self, journal, profile, target):
            seen.update(target=target)
            return {'ok': True}

    assert main(['--config-dir', str(tmp_path), 'next', 'other/repo#7', '--profile', 'p'], runtimes=[Runtime()]) == 0
    assert seen == {'target': 'other/repo#7'}
    for target, message in (('other/repo#7', 'does not match profile'), ('demo/repo', 'owner/repo#number')):
        capsys.readouterr()
        assert main(['--config-dir', str(tmp_path), 'next', target, '--profile', 'p'],
                    runtimes=[OrcaRuntime(github=GitHub(runner=lambda _: 1 / 0))]) == 1
        assert message in _json.loads(capsys.readouterr().out)['message']


def test_review_channel_is_recognized(tmp_path):
    reviews = [{'id': 'r1', 'url': 'u1', 'state': 'COMMENTED', 'submittedAt': '2026-01-01T00:00:00Z', 'commit': {'oid': HEAD},
                'body': envelope('technical-review')}]
    runtime = OrcaRuntime(github=GitHub(runner=answering(lambda _: pull([], reviews=reviews))), validator=lambda report: True)
    profile = ProjectProfile(name='p', file=tmp_path / 'p.json', domain='demo',
                             config={'repository': 'demo/repo',
                                     'lifecycle': ['technical_review', 'architectural_review'],
                                     'report_stages': {'technical-review': 'technical_review'}})
    result = runtime.next(Journal(tmp_path / 'j.db'), profile, 7)
    assert result['completed_stages'] == ['technical_review']
    assert result['next'] == 'architectural_review'
    assert result['publication'][0]['channel'] == 'review'


def test_conflicting_duplicate_uuid_is_dropped():
    same_id = '123e4567-e89b-42d3-a456-426614174000'
    artifacts = [{'body': envelope('technical-review', report_id=same_id), 'url': 'u1'},
                 {'body': envelope('architectural-review', report_id=same_id), 'url': 'u2'}]
    assert acp_reports(artifacts, repository='demo/repo', pr=7) == []


def test_invalid_envelopes_report_reasons():
    artifacts = [{'body': envelope('technical-review', pr=8), 'url': 'u1', 'channel': 'comment'},
                 {'body': envelope('technical-review', report_id='zzzzzzzz-e89b-42d3-a456-426614174000'), 'url': 'u2'}]
    invalid = invalid_envelopes(artifacts, repository='demo/repo', pr=7)
    assert len(invalid) == 2
    assert 'pr_mismatch' in invalid[0]['reasons']
    assert 'report_id' in invalid[1]['reasons']


def test_work_unit_links_issue_and_pr_across_restart(tmp_path):
    linked = pull([])
    linked['closingIssuesReferences'] = [{'number': 42}]
    runtime = OrcaRuntime(github=GitHub(runner=answering(lambda _: linked)))
    profile = ProjectProfile(name='p', file=tmp_path / 'p.json', domain='demo',
                             config={'repository': 'demo/repo', 'issue': 42})
    journal = Journal(tmp_path / 'j.db')
    record = journal.reserve(operation_key='k42', capability='dispatch_developer',
                             target='demo/repo#42', resource=ResourceRef('n', 'k', 'a'))[0]
    result = runtime.next(journal, profile, 100)
    assert result['work_unit'] == 'demo/repo#42'
    assert result['pr_ref'] == 'demo/repo#pr100'
    assert record['operation_id'] in result['pending_operations']
    reopened = Journal(tmp_path / 'j.db')
    unit = units.record(reopened, 'demo/repo#42')
    assert unit['issue'] == 42 and unit['pr'] == 100 and unit['profile'] == 'p'


def test_blocking_decision_routes_to_corrections():
    reports = acp_reports([{'body': envelope('architectural-reassessment', decision='MERGE_NOT_RECOMMENDED'), 'url': 'u'}],
                          repository='demo/repo', pr=7)
    result = reconstruct(repository='demo/repo', pr=7, pull=pull([]), reports=reports,
                         lifecycle=('technical_review',),
                         report_stages={'architectural-reassessment': 'reassessment'},
                         decision_map={'MERGE_NOT_RECOMMENDED': 'corrections'})
    assert result['assessment']['blocking'] is True
    assert result['next'] == 'corrections'
    assert result['merge_ready'] is False


def test_checks_and_draft_gate_merge_readiness():
    pending = pull([])
    pending['statusCheckRollup'] = [{'name': 'tests', 'status': 'IN_PROGRESS', 'conclusion': None}]
    result = reconstruct(repository='demo/repo', pr=7, pull=pending, reports=[],
                         lifecycle=('technical_review',))
    assert result['gates']['ci'] == 'pending'
    assert 'checks_pending' in result['blocked']
    assert result['merge_ready'] is False
    assert result['next'] == 'technical_review'

    passing = pull([])
    passing['statusCheckRollup'] = [{'name': 'tests', 'status': 'COMPLETED', 'conclusion': 'SUCCESS'}]
    without_review = reconstruct(repository='demo/repo', pr=7, pull=passing, reports=[],
                                 lifecycle=('technical_review',))
    assert without_review['gates']['ci'] == 'passed'
    assert without_review['merge_ready'] is False  # P1-26: no review, no merge

    reviewed = acp_reports([{'body': envelope('technical-review', decision='MERGE_RECOMMENDED'), 'url': 'u'}],
                           repository='demo/repo', pr=7)
    ready = reconstruct(repository='demo/repo', pr=7, pull=passing, reports=reviewed,
                        lifecycle=('technical_review',),
                        report_stages={'technical-review': 'technical_review'})
    assert ready['merge_ready'] is True


def test_closed_without_merge_is_explicit():
    result = reconstruct(repository='demo/repo', pr=7, pull=pull([], state='CLOSED'), reports=[])
    assert result['next'] == 'closed_unmerged'
    assert 'closed_unmerged' in result['blocked']


def test_conflicting_uuid_stays_invalid():
    same = '123e4567-e89b-42d3-a456-426614174000'
    artifacts = [{'body': envelope('technical-review', report_id=same, decision='MERGE_RECOMMENDED')},
                 {'body': envelope('technical-review', report_id=same, decision='MERGE_NOT_RECOMMENDED')},
                 {'body': envelope('technical-review', report_id=same)}]
    assert acp_reports(artifacts, repository='demo/repo', pr=7) == []


def test_base_change_invalidates_report():
    reports = acp_reports([{'body': envelope('technical-review'), 'url': 'u'}],
                          repository='demo/repo', pr=7)
    changed = reconstruct(repository='demo/repo', pr=7, pull=pull([], base='c' * 40),
                          reports=reports, lifecycle=('technical_review',),
                          report_stages={'technical-review': 'technical_review'})
    assert changed['stale_reports'] == 1 and changed['completed_stages'] == []
    unknown = reconstruct(repository='demo/repo', pr=7, pull=pull([], base=None),
                          reports=reports, lifecycle=('technical_review',),
                          report_stages={'technical-review': 'technical_review'})
    assert unknown['unverifiable_reports'] == 1 and unknown['completed_stages'] == []


def test_gate_vocabulary_is_normalized():
    from sawe_dev.observation import checks_state, mergeable_state
    assert checks_state([]) == 'unknown'
    assert checks_state([{'status': 'COMPLETED', 'conclusion': 'WEIRD'}]) == 'unknown'
    assert checks_state([{'status': 'COMPLETED', 'conclusion': 'FAILURE'}]) == 'failed'
    assert checks_state([{'status': 'IN_PROGRESS'}]) == 'pending'
    assert checks_state([{'status': 'COMPLETED', 'conclusion': 'SUCCESS'}]) == 'passed'
    assert mergeable_state('CONFLICTING') == 'conflicting'
    assert mergeable_state('UNKNOWN') == 'unknown'
    assert mergeable_state(None) == 'unknown'
    assert mergeable_state('MERGEABLE') == 'mergeable'


def test_issue_pr_association_is_not_presumed(tmp_path):
    pulls = {100: pull([]), 200: pull([])}
    runtime = OrcaRuntime(github=GitHub(runner=answering(pulls.get)))
    profile = ProjectProfile(name='p', file=tmp_path / 'p.json', domain='demo',
                             config={'repository': 'demo/repo', 'issue': 42})
    journal = Journal(tmp_path / 'j.db')
    first = runtime.next(journal, profile, 100)
    second = runtime.next(journal, profile, 200)
    assert first['work_unit'] == 'demo/repo#pr100' and first['issue_association'] == 'unverified'
    assert second['work_unit'] == 'demo/repo#pr200'
    assert units.record(journal, 'demo/repo#42') is None


def _profile(tmp_path, **config):
    return ProjectProfile(name='p', file=tmp_path / 'p.json', domain='demo',
                          config={'repository': 'demo/repo', **config})


def test_field_order_does_not_change_the_decision():
    first = json.dumps({'protocol_version': '1.0', 'report_id': '123e4567-e89b-42d3-a456-426614174000',
                        'report_type': 'technical-review', 'role': 'reviewer', 'repository': 'demo/repo',
                        'pr': 7, 'head_sha': HEAD, 'base': {'ref': 'develop', 'sha': BASE},
                        'decision': 'MERGE_RECOMMENDED'})
    second = json.dumps({'decision': 'MERGE_RECOMMENDED', 'base': {'sha': BASE, 'ref': 'develop'},
                         'head_sha': HEAD, 'pr': 7, 'repository': 'demo/repo', 'role': 'reviewer',
                         'report_type': 'technical-review', 'report_id': '123e4567-e89b-42d3-a456-426614174000',
                         'protocol_version': '1.0'})
    results = []
    for body in (first, second):
        reports = acp_reports([{'body': f'<!-- {body} -->', 'url': 'u'}], repository='demo/repo', pr=7)
        results.append(reconstruct(repository='demo/repo', pr=7, pull=pull([]), reports=reports,
                                   lifecycle=('technical_review',),
                                   report_stages={'technical-review': 'technical_review'}))
    assert results[0]['assessment'] == results[1]['assessment']
    assert results[0]['completed_stages'] == results[1]['completed_stages']


@pytest.mark.parametrize('decision', ['AWAITING_VALIDATION', 'BLOCKERS_FOUND', 'NOT_READY', 'NOT_VERIFIABLE', 'MERGE_NOT_RECOMMENDED'])
def test_blocking_decisions_prevent_readiness(decision):
    reports = acp_reports([{'body': envelope('technical-review', decision=decision), 'url': 'u'}],
                          repository='demo/repo', pr=7)
    passing = pull([], checks=[{'name': 'tests', 'status': 'COMPLETED', 'conclusion': 'SUCCESS'}])
    result = reconstruct(repository='demo/repo', pr=7, pull=passing, reports=reports,
                         lifecycle=('technical_review',),
                         report_stages={'technical-review': 'technical_review'})
    assert result['merge_ready'] is False


def test_ready_overrides_nothing_when_blocking_dimension_exists():
    reports = acp_reports([{'body': envelope('technical-review', decision='MERGE_NOT_RECOMMENDED'), 'url': 'u1'},
                           {'body': envelope('architectural-review', decision='READY'), 'url': 'u2'}],
                          repository='demo/repo', pr=7)
    result = reconstruct(repository='demo/repo', pr=7, pull=pull([]), reports=reports,
                         lifecycle=('technical_review',),
                         report_stages={'technical-review': 'technical_review'})
    assert result['assessment']['primary'] == 'MERGE_NOT_RECOMMENDED'
    assert result['merge_ready'] is False


def test_required_checks_must_be_present():
    passing = pull([], checks=[{'name': 'lint', 'status': 'COMPLETED', 'conclusion': 'SUCCESS'}])
    result = reconstruct(repository='demo/repo', pr=7, pull=passing, reports=[],
                         required_checks=('tests',))
    assert result['required_checks']['unproven'] == ['tests']
    assert 'required_checks_unproven' in result['blocked']


def test_pending_operations_block_readiness():
    reports = acp_reports([{'body': envelope('technical-review', decision='MERGE_RECOMMENDED'), 'url': 'u'}],
                          repository='demo/repo', pr=7)
    passing = pull([], checks=[{'name': 'tests', 'status': 'COMPLETED', 'conclusion': 'SUCCESS'}])
    result = reconstruct(repository='demo/repo', pr=7, pull=passing, reports=reports,
                         lifecycle=('technical_review',),
                         report_stages={'technical-review': 'technical_review'},
                         pending_operations=1)
    assert result['merge_ready'] is False
    assert 'pending_operations' in result['blocked']


def test_external_acp_validator_is_applied(tmp_path):
    validator = tmp_path / 'validator.py'
    validator.write_text("import json,sys\nsys.exit(0 if json.load(open(sys.argv[1])).get('report_type')=='technical-review' else 1)\n")
    profile = _profile(tmp_path, acp_validator=str(validator))
    reviews = [{'id': 'r1', 'url': 'u1', 'state': 'COMMENTED', 'submittedAt': '2026-01-01T00:00:00Z', 'commit': {'oid': HEAD},
                'body': envelope('technical-review')},
               {'id': 'r2', 'url': 'u2', 'state': 'COMMENTED', 'submittedAt': '2026-01-01T00:00:00Z', 'commit': {'oid': HEAD},
                'body': envelope('architectural-review')}]
    runtime = OrcaRuntime(github=GitHub(runner=answering(lambda _: pull([], reviews=reviews))))
    result = runtime.next(Journal(tmp_path / 'j.db'), profile, 7)
    assert [r['type'] for r in result['publication']] == ['technical-review']
