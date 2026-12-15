import json

from sawe.evidence import acp_reports, invalid_envelopes
from sawe.observation import reconstruct
from sawe.journal import Journal
from sawe.profile import ProjectProfile
from sawe_orca.github import GitHub
from sawe_orca.runtime import OrcaRuntime


HEAD = 'a' * 40


def envelope(report_type, head=HEAD, pr=7, repo='demo/repo'):
    data = {'protocol_version': '1.0', 'report_id': '123e4567-e89b-42d3-a456-426614174000',
            'report_type': report_type, 'role': 'reviewer', 'repository': repo, 'pr': pr,
            'head_sha': head}
    return f'<!-- {json.dumps(data)} -->\n\nParecer.'


def pull(comments, *, head=HEAD, state='OPEN', merged=None, draft=False, reviews=None):
    return {'number': 7, 'state': state, 'url': 'https://github.com/demo/repo/pull/7',
            'headRefOid': head, 'baseRefName': 'develop', 'isDraft': draft, 'mergedAt': merged,
            'comments': comments, 'reviews': reviews or []}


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


def test_next_rejects_repository_mismatch(tmp_path):
    runtime = OrcaRuntime(github=GitHub(runner=lambda _: pull([])))
    profile = ProjectProfile(name='p', file=tmp_path / 'p.json', domain='demo',
                             config={'repository': 'demo/repo'})
    import pytest
    with pytest.raises(ValueError, match='does not match profile'):
        runtime.next(Journal(tmp_path / 'j.db'), profile, 7, repository='other/repo')


def test_cli_forwards_target_repository(tmp_path):
    from sawe.cli import main
    import json as _json
    profile = {'schema_version': 1, 'name': 'p', 'domain': 'd', 'config': {'repository': 'demo/repo'}}
    (tmp_path / 'profiles').mkdir()
    (tmp_path / 'profiles/p.json').write_text(_json.dumps(profile))
    seen = {}

    class Runtime:
        def next(self, journal, profile, pr, repository=None):
            seen.update(pr=pr, repository=repository)
            return {'ok': True}

    assert main(['--config-dir', str(tmp_path), 'next', 'other/repo#7', '--profile', 'p'], runtime=Runtime()) == 0
    assert seen == {'pr': 7, 'repository': 'other/repo'}


def test_review_channel_is_recognized(tmp_path):
    reviews = [{'id': 'r1', 'url': 'u1', 'state': 'COMMENTED', 'submittedAt': 's',
                'body': envelope('technical-review')}]
    runtime = OrcaRuntime(github=GitHub(runner=lambda _: pull([], reviews=reviews)))
    profile = ProjectProfile(name='p', file=tmp_path / 'p.json', domain='demo',
                             config={'repository': 'demo/repo',
                                     'lifecycle': ['technical_review', 'architectural_review'],
                                     'report_stages': {'technical-review': 'technical_review'}})
    result = runtime.next(Journal(tmp_path / 'j.db'), profile, 7)
    assert result['completed_stages'] == ['technical_review']
    assert result['next'] == 'architectural_review'
    assert result['reports'][0]['channel'] == 'review'


def test_invalid_envelopes_report_reasons():
    artifacts = [{'body': envelope('technical-review', pr=8), 'url': 'u1', 'channel': 'comment'},
                 {'body': envelope('technical-review').replace('123e4567', 'zzzzzzzz'), 'url': 'u2'}]
    invalid = invalid_envelopes(artifacts, repository='demo/repo', pr=7)
    assert len(invalid) == 2
    assert 'pr_mismatch' in invalid[0]['reasons']
    assert 'report_id' in invalid[1]['reasons']
