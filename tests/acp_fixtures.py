"""Synthetic PR published as ``gh`` returns it, with complete ACP 1.0 envelopes."""
import json
import os
import re
import subprocess
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sawe.journal import Journal, JournalReading
from sawe.profile import ProjectProfile
from sawe_orca.github import GitHub, GitHubError
from sawe_orca.runtime import OrcaRuntime

REPO, PR = 'A11yDevs/acessilia', 999999
H1, H2, H3, BASE = 'a' * 40, 'c' * 40, 'd' * 40, 'b' * 40
SKILLS = {'developer': 'acessilia-developer@1.2', 'reviewer': 'acessilia-reviewer@1.1',
          'architect': 'acessilia-architecture-review@1.2'}
ROLES = {'implementation-report': 'developer', 'correction-report': 'developer',
         'technical-review': 'reviewer', 'architectural-review': 'architect',
         'architectural-reassessment': 'architect'}


def define_domain(config, name='software-development', capabilities=('dispatch_developer',)):
    """The definition a profile refers to: the name of who serves it, and the activities of its work."""
    directory = config / 'domains' / name
    directory.mkdir(parents=True)
    (directory / 'domain.json').write_text(json.dumps({'schema_version': 2, 'name': name, 'capabilities': list(capabilities)}))


PASSED = [{'name': 'tests', 'status': 'COMPLETED', 'conclusion': 'SUCCESS'}]
PENDING = [{'name': 'tests', 'status': 'IN_PROGRESS', 'conclusion': None}]
PROFILE = {
    'repository': REPO,
    'lifecycle': ['implementation', 'technical_review', 'architectural_review', 'reassessment', 'merge'],
    'report_stages': {'implementation-report': 'implementation', 'technical-review': 'technical_review',
                      'architectural-review': 'architectural_review',
                      'architectural-reassessment': 'reassessment'},
    'decision_map': {'MERGE_NOT_RECOMMENDED': 'corrections', 'AWAITING_VALIDATION': 'validation',
                     'MERGE_RECOMMENDED': 'maintainer_review'},
    'required_checks': ['tests'],
}


def now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')  # as GitHub: whole seconds


def finding(fid='RV-01', status='OPEN', blocking=None):
    if blocking is None:
        blocking = status not in ('RESOLVED', 'WITHDRAWN')
    return {'id': fid, 'origin': 'reviewer' if fid.startswith('RV') else 'architect',
            'original_severity': 'P1', 'assessed_severity': 'P1', 'status': status,
            'blocking': blocking, 'reason': 'Synthetic.', 'evidence_ids': ['E-01']}


def proposal(fid='RV-01', value='FIX_REPORTED'):
    return {'id': fid, 'proposal': value, 'reason': 'Synthetic.', 'evidence_ids': ['E-01']}


def supersedes(ref):
    return {'kind': ref[0], 'id': ref[1], 'relation': 'supersedes'}


def considers(ref):
    return {'kind': ref[0], 'id': ref[1], 'relation': 'considers'}


def responds_to(ref):
    return {'kind': ref[0], 'id': ref[1], 'relation': 'responds_to'}


class PullRequest:
    """Mutable published state of one PR; ``gh`` is the read-only runner over it."""

    def __init__(self, head=H1, base=BASE):
        self.head, self.base, self.checks = head, base, PASSED
        self.draft, self.mergeable, self.state = False, 'MERGEABLE', 'OPEN'
        self.closing, self.comments, self.reviews, self.reports = [], [], [], []
        self.calls = []
        self.title, self.body, self.files, self.changed = 't', '', ['src/a.py'], None
        self.renamed = {}  # new name: old name
        # Names, or (name, application id); None: the rules cannot be read.
        self.ruleset, self.held, self.applications, self.others = ['tests'], [], {}, {}
        self.fork = {'isCrossRepository': False}  # or where the branch of the PR is
        self._number = 100

    def post(self, body, channel='comment'):
        self._number += 1
        n = self._number
        if channel == 'review':
            self.reviews.append({'id': f'PRR_{n}', 'state': 'COMMENTED', 'submittedAt': now(), 'body': body,
                                 'includesCreatedEdit': False, 'commit': {'oid': self.head}})
            return 'review', n
        self.comments.append({'id': f'IC_{n}', 'createdAt': now(), 'body': body, 'includesCreatedEdit': False,
                              'url': f'https://github.com/{REPO}/pull/{PR}#issuecomment-{n}'})
        return 'issue_comment', n

    def _date_before(self, number, at, now):
        """What a report replaces was published in an earlier second, and so was what that one replaced: the clock here is too fast."""
        for item, date in ((i, d) for some, d in ((self.comments, 'createdAt'), (self.reviews, 'submittedAt')) for i in some):
            if item['id'].endswith(f'_{number}') and at <= datetime.fromisoformat(item[date].replace('Z', '+00:00')) <= now:
                item[date] = (at - timedelta(seconds=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
                for found in re.findall(r'"id": (\d+),\s*"relation": "supersedes"', item['body']):
                    self._date_before(found, at - timedelta(seconds=1), now)

    def report(self, report_type, findings=(), references=(), *, verdict=None, channel=None, **changes):
        """Publish a conforming report; ``changes`` deliberately break or vary it."""
        role = ROLES[report_type]
        data = {'protocol_version': '1.0', 'report_id': str(uuid.uuid4()), 'role': role,
                'skill': SKILLS[role], 'report_type': report_type, 'repository': REPO, 'pr': PR,
                'head_sha': self.head, 'base': {'ref': 'develop', 'sha': self.base},
                'references': list(references), 'findings': list(findings),
                'evidence': [{'id': 'E-01', 'kind': 'CODE', 'provenance': 'OBSERVED', 'sha': self.head,
                              'source': 'Synthetic.', 'summary': 'Synthetic.'},
                             {'id': 'E-02', 'kind': 'CI', 'provenance': 'OBSERVED', 'sha': self.head,
                              'source': 'Synthetic.', 'summary': 'Synthetic.'}],
                'limitations': ['Synthetic example; not a real publication.']}
        if report_type in ('correction-report', 'architectural-reassessment'):
            data['previous_head_sha'] = H1
        if role == 'developer':
            data['delivery'] = {'state': 'PUBLISHED', 'ci': 'PASSED'}
        else:
            blocking = any(f['blocking'] for f in data['findings'])
            data['assessment'] = {'technical': 'CHANGES_REQUIRED' if blocking else 'NO_BLOCKERS', 'ci': 'PASSED'}
            if role == 'architect':
                data['assessment'].update(
                    administrative='READY', additional_reviewer_required=False, reviewer_reason='Synthetic.',
                    verdict=verdict or ('MERGE_NOT_RECOMMENDED' if blocking else 'MERGE_RECOMMENDED'))
        data.update(changes)
        for ref in references:
            if ref['relation'] == 'supersedes':
                self._date_before(ref['id'], *[datetime.now(timezone.utc).replace(microsecond=0)] * 2)
        self.reports.append(data)
        return self.post(envelope(data), channel or ('review' if role == 'reviewer' else 'comment'))

    def published(self, asked, size=100):
        """One page of the comments or of the reviews, as GitHub's GraphQL gives it."""
        if asked['number'] != str(PR):
            if int(asked['number']) not in self.others:
                return json.dumps({'data': {'repository': {'pullRequest': None}}})
            return self.others[int(asked['number'])].published(
                {**asked, 'number': str(PR), '_fixture_pr': asked['number']}, size)
        number = int(asked.get('_fixture_pr', PR))
        channel = 'comments' if ' comments(' in asked['query'] else 'reviews'
        items = getattr(self, channel)
        first = int(asked.get('after', 'page:0').partition(':')[2])
        nodes = [{'fullDatabaseId': i['id'].partition('_')[2], 'includesCreatedEdit': False,
                  'url': f'https://github.com/{REPO}/pull/{number}#pullrequestreview-{i["id"][4:]}', **i} for i in items[first:first + size]]
        more = first + size < len(items)
        return json.dumps({'data': {'repository': {'nameWithOwner': REPO, 'pullRequest': {'number': number, 'headRefOid': self.head, 'baseRefOid': self.base, channel: {
            'totalCount': len(items), 'nodes': nodes,
            'pageInfo': {'hasNextPage': more, 'endCursor': f'page:{first + len(nodes)}' if nodes else None}}}}}})

    def gh(self, args):
        self.calls.append(args[1:])
        if args[1:3] == ['api', 'graphql']:
            return self.published(dict(a.split('=', 1) for a in args[3:] if '=' in a))
        if args[1] == 'api' and '/rules/branches/' in args[2]:
            if self.ruleset is None:
                raise GitHubError('HTTP 403')
            return json.dumps([[{'type': 'deletion'}, {'type': 'required_status_checks', 'parameters': {
                'required_status_checks': [
                    {'context': r} if isinstance(r, str) else {'context': r[0], 'integration_id': r[1]}
                    for r in self.ruleset]}}]])
        if args[1] == 'api' and '/files?' in args[2]:
            return json.dumps([[{'filename': p, 'status': 'modified',
                                 **({'previous_filename': self.renamed[p]} if p in self.renamed else {})}
                                for p in self.files]])
        if args[1] == 'api' and '/check-runs?' in args[2]:
            return json.dumps([{'check_runs': [{'id': i, 'app': {'id': app}} for i, app in self.applications.items()]}])
        if args[1] == 'api' and '/branches/' in args[2]:
            return json.dumps({'name': 'develop', 'protected': True, 'protection': {
                'required_status_checks': {'contexts': []}}})
        if args[1] == 'api' and '/actions/runs?' in args[2]:
            return json.dumps({'workflow_runs': [
                {'name': n, 'conclusion': 'action_required'} if isinstance(n, str) else n for n in self.held]})
        for number, other in self.others.items():
            if args[1] == 'api' and f'/pulls/{number}/' in args[2]:
                return other.gh([*args[:2], args[2].replace(f'/pulls/{number}/', f'/pulls/{PR}/'), *args[3:]])
        assert args[1:3] == ['pr', 'view']
        if args[3] != str(PR):
            if int(args[3]) not in self.others:
                raise GitHubError('not a pull request')
            return json.dumps({**json.loads(self.others[int(args[3])].gh([*args[:3], str(PR), *args[4:]])),
                               'number': int(args[3]), 'url': f'https://github.com/{REPO}/pull/{args[3]}'})
        return json.dumps({
            'number': PR, 'state': self.state, 'url': f'https://github.com/{REPO}/pull/{PR}', 'title': self.title, 'body': self.body,
            'isDraft': self.draft, 'mergedAt': None, 'headRefOid': self.head, 'baseRefOid': self.base,
            'baseRefName': 'develop', 'mergeable': self.mergeable, 'statusCheckRollup': self.checks,
            'changedFiles': self.changed or len(self.files),
            'closingIssuesReferences': [{'number': n} for n in self.closing], **self.fork})


def envelope(data, marker='acessilia-agent-report'):
    return f'<!-- {marker}: json\n{json.dumps(data, indent=2)}\n-->\n\n## Report\n'


class Observer:
    """``sawe next`` through the real runtime; a new instance is a restart.

    Before each answer, ``sawe context`` has to give the same one and write nothing,
    unless ``compared`` is turned off to count what one command alone does.
    """

    compared = True

    def __init__(self, pull, path: Path, **config):
        self.pull, self.path = pull, path
        self.profile = ProjectProfile(name='p', file=path / 'p.json', domain='software-development', config={**PROFILE, **config})

    @property
    def journal(self):
        return Journal(self.path / 'journal.db')

    def context(self, runtime):
        self.journal  # it exists before anybody reads it
        calls, before = len(self.pull.calls), self.recorded()
        seen = runtime.context(JournalReading(self.path / 'journal.db'), self.profile, f'{REPO}#{PR}')
        assert self.recorded() == before
        del self.pull.calls[calls:]
        return seen

    def recorded(self):
        """The bytes of the journal that hold something: the index of the WAL is SQLite's own."""
        found = {p.name: p.read_bytes() for p in self.path.glob('journal.db*') if not p.name.endswith('-shm')}
        return {name: content for name, content in found.items() if content}

    def next(self):
        # Fixtures are conforming by construction; a configured validator takes over.
        stub = None if 'acp_validator' in self.profile.config else (lambda report: True)
        runtime = OrcaRuntime(github=GitHub(runner=self.pull.gh), validator=stub)
        seen = self.context(runtime) if self.compared else None
        result = runtime.next(self.journal, self.profile, PR)
        assert_coherent(result)
        if seen is not None:
            assert_same_answer(seen, result)
        return result


def assert_same_answer(context, result):
    """``sawe context`` says what ``sawe next`` does, or says that it could not read what that needs."""
    now = context['now']
    if now['next_kind'] == 'unavailable':
        short = [*now.get('unread', ()), *now.get('partly_read', ())]
        assert short and all(context['sources'][name]['status'] != 'read' for name in short)
        # What is known stays; what would be acted upon does not.
        assert now.get('transition') is None and now.get('merge_ready') is None and 'transitions' not in now.get('detail', {})
        assert not any(d.get('ready') for d in context['decisions'])
        return
    assert {k: now[k] for k in ('next', 'next_kind', 'merge_ready', 'impediments', 'pending_stage')} == {
        k: result[k] for k in ('next', 'next_kind', 'merge_ready', 'impediments', 'pending_stage')}
    told = now.get('stages')
    if told is not None and getattr(told, 'known', True):  # one evaluation, in every scenario of the suite (ET-03, ET-04)
        actions = told['actions'] if isinstance(told, dict) else told.actions
        assert [(a['action'], a['stage'], a['admitted'] is True, [*(u['fact'] for u in a['unmet']), *(b['reason'] for b in a['because'])])
                for a in actions or ()] == [(t['name'], t['stage'], t['eligible'], t['unmet']) for t in result['transitions']] or now['next_kind'] == 'terminal'
        for a in actions:
            certain = any(u['found'] is not None for u in a['unmet']) or any(b['certain'] for b in a['because'])
            assert (a['admitted'] is False) == certain and all(u['found'] is not u['expected'] for u in a['unmet'])
            assert all(b['certain'] == (b['reason'] != 'operation_overlap_unknown') for b in a['because'])
    assert now['transition'] == result['selected_transition'] and context['work_unit'] == result['work_unit']
    assert [(f['key'], f['state']) for f in context['findings']['items']] == [
        (i['key'], i['state']) for i in result['findings']['items']]
    assert {o['id'] for o in context['operations']['items']} >= {o['operation_id'] for o in result['operations']}


def assert_coherent(result):
    """The decision can never contradict the facts published next to it."""
    facts = result['findings']
    eligible = [t for t in result['transitions'] if t['eligible']]
    if result['merge_ready']:
        if result['work_class']['waived']:  # a class without reviews: nobody assessed anything
            assert facts['items'] == facts['assessments'] == facts['gaps'] == []
            assert result['work_class']['status'] == 'verified'
        else:
            assert facts['all_required_findings_resolved'] is True
            assert facts['correctable_blocking_findings_present'] is False
        assert result['blocked'] == []
        assert [t['name'] for t in eligible] == ['request_merge_decision']
    else:
        assert not any(t['human_only'] for t in eligible)
        assert result['blocked'] or result['merged'] or not result['transitions']
    assert (result['next_kind'] == 'action') is bool(eligible)
    if eligible:
        assert result['next'] == eligible[0]['stage']


def installed_validator():
    """(script, interpreter) of the normative validator, when this host has one."""
    script = Path(os.environ.get('SAWE_ACP_VALIDATOR',
                                 '~/.config/coding-agents/protocols/validate_report.py')).expanduser()
    python = os.environ.get('SAWE_ACP_PYTHON')
    if not python or not script.is_file():
        return None
    probe = subprocess.run([python, '-c', 'import jsonschema'], capture_output=True)
    return (str(script), python) if probe.returncode == 0 else None
