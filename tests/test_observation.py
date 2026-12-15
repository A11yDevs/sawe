import json

from sawe.evidence import acp_reports, invalid_envelopes
from sawe.observation import reconstruct
from sawe.journal import Journal
from sawe.profile import ProjectProfile
from sawe_orca.github import GitHub
from sawe_orca.runtime import OrcaRuntime


def envelope(report_type, head='abc'):
    data = {'protocol_version': '1.0', 'report_id': 'r-1', 'report_type': report_type,
            'role': 'reviewer', 'repository': 'demo/repo', 'pr': 7, 'head_sha': head}
    return f'<!-- {json.dumps(data)} -->\n\nParecer.'


def pull(comments, *, head='abc', state='OPEN', merged=None, draft=False):
    return {'number': 7, 'state': state, 'url': 'https://github.com/demo/repo/pull/7',
            'headRefOid': head, 'baseRefName': 'develop', 'isDraft': draft, 'mergedAt': merged,
            'comments': comments}


def test_evidence_extraction():
    comments = [{'body': envelope('technical-review'), 'url': 'u1'},
                {'body': '<!-- {"report_type": "technical-review"} -->', 'url': 'u2'},
                {'body': 'texto sem envelope', 'url': 'u3'}]
    reports = acp_reports(comments)
    assert [r['report_type'] for r in reports] == ['technical-review']
    assert invalid_envelopes(comments) == 1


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
    reports = acp_reports([{'body': envelope('technical-review', head='old'), 'url': 'u1'}])
    result = reconstruct(repository='demo/repo', pr=7, pull=pull([]), reports=reports,
                         lifecycle=('technical_review',),
                         report_stages={'technical-review': 'technical_review'})
    assert result['completed_stages'] == []
    assert result['stale_reports'] == 1
    assert result['next'] == 'technical_review'


def test_merged_pr_is_terminal():
    result = reconstruct(repository='demo/repo', pr=7, pull=pull([], state='MERGED', merged='2026-12-14'),
                         reports=[], lifecycle=('technical_review',))
    assert result['merged'] is True and result['next'] == 'merged'


def test_draft_is_blocked():
    result = reconstruct(repository='demo/repo', pr=7, pull=pull([], draft=True), reports=[],
                         lifecycle=('technical_review',))
    assert 'draft' in result['blocked']


def test_work_unit_survives_restart(tmp_path):
    def runner(_):
        return pull([{'body': envelope('technical-review'), 'url': 'u1'}])

    runtime = OrcaRuntime(github=GitHub(runner=runner))
    profile = ProjectProfile(name='p', file=tmp_path / 'p.json', domain='demo',
                             config={'repository': 'demo/repo', 'lifecycle': ['technical_review'],
                                     'report_stages': {'technical-review': 'technical_review'}})
    journal = Journal(tmp_path / 'j.db')
    result = runtime.next(journal, profile, 7)
    assert result['next'] == 'maintainer_review'
    reopened = Journal(tmp_path / 'j.db')
    record = reopened.get_work_unit('demo/repo#pr7')
    assert record and record['pr'] == 7 and record['profile'] == 'p'
